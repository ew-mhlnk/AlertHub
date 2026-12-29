"""События order.updated и employee.updated: сотрудники и заказы вне рейсов (D-15, D-18)."""

import json
from datetime import datetime

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import TRIP_START, at
from helpers.rules_stack import process_trip_event
from shared.clock import to_contract_time
from tms_mock import events

Body = dict[str, object]
ORDER = "660001"
DATES_KEY = f"TECH-TRIP-DATES:order:{ORDER}"
TECHNICIAN: Body = {
    "active": True, "tabn": "000777", "full_name": "Тестовый Техник", "phone": "+375290000000", "position_code": "22",
}  # fmt: skip


def _raw(body: Body) -> RawTelemetry:
    return RawTelemetry(str(body["event"]), json.dumps(body).encode(), TelemetryOrigin.BROKER)


async def _send(store: InMemoryIngestion, body: Body) -> IngestionOutcome:
    return await process_trip_event(store).execute(_raw(body))


def _waiting(minute: float, **changes: object) -> Body:
    changed_at: datetime = at(minute)
    return events.order_event(ORDER, "waiting", changed_at, {**events.sample_order(TRIP_START), **changes})


def _dates_alert(store: InMemoryIngestion) -> AlertStatus:
    [alert] = [item for item in store.rules.alerts if item.dedup_key == DATES_KEY]
    return alert.status


async def test_waiting_order_without_date_asks_its_manager() -> None:
    store = InMemoryIngestion()
    rule = RecipientRule("TECH-TRIP-DATES", 0, RecipientRole.MANAGER, 900, True, (), None)
    store.notifications.rules["TECH-TRIP-DATES"] = [rule]
    assert await _send(store, _waiting(-60, planned_unloading_at=None)) is IngestionOutcome.ACCEPTED
    [alert] = store.rules.alerts
    assert (alert.dedup_key, alert.trip_id) == (DATES_KEY, None)
    [assignment] = store.notifications.assignments_of(alert.id)
    assert store.notifications.employees[assignment.employee_id].full_name == "Тестовый Менеджер"

    await _send(store, _waiting(-50))
    assert _dates_alert(store) is AlertStatus.AUTO_RESOLVED


async def test_request_stays_the_same_when_order_goes_into_trip() -> None:
    store = InMemoryIngestion()
    await _send(store, _waiting(-60, planned_unloading_at=None))
    snapshot = events.sample_trip_snapshot(TRIP_START)
    snapshot["legs"][0]["planned_unloading_at"] = None  # type: ignore[index]
    await _send(store, events.trip_event("trip.opened", "T-100", snapshot, at(-50)))
    await _send(store, events.order_event(ORDER, "in_trip", at(-49)))
    assert _dates_alert(store) is AlertStatus.CREATED  # одна просьба, она всё ещё открыта


async def test_cancelled_order_closes_requests() -> None:
    store = InMemoryIngestion()
    await _send(store, _waiting(-60, planned_loading_at=None, loading_point=None))
    assert len(store.rules.alerts) == 2
    await _send(store, events.order_event(ORDER, "gone", at(-50)))
    assert {alert.status for alert in store.rules.alerts} == {AlertStatus.AUTO_RESOLVED}


async def _cancel_trip(store: InMemoryIngestion, minute: float) -> None:
    cancelled: Body = {"cancelled_at": to_contract_time(at(minute))}
    await _send(store, events.trip_event("trip.cancelled", "T-100", cancelled, at(minute)))


async def test_request_opened_before_trip_closes_with_deleted_trip() -> None:
    store = InMemoryIngestion()
    await _send(store, _waiting(-60, planned_unloading_at=None))
    snapshot = events.sample_trip_snapshot(TRIP_START)
    snapshot["legs"][0]["planned_unloading_at"] = None  # type: ignore[index]
    await _send(store, events.trip_event("trip.opened", "T-100", snapshot, at(-50)))
    await _send(store, events.order_event(ORDER, "in_trip", at(-49)))
    await _cancel_trip(store, -40)
    assert _dates_alert(store) is AlertStatus.AUTO_RESOLVED


async def test_request_stays_when_order_of_deleted_trip_waits_again() -> None:
    store = InMemoryIngestion()
    await _send(store, _waiting(-60, planned_unloading_at=None))
    snapshot = events.sample_trip_snapshot(TRIP_START)
    snapshot["legs"][0]["planned_unloading_at"] = None  # type: ignore[index]
    await _send(store, events.trip_event("trip.opened", "T-100", snapshot, at(-50)))
    await _send(store, _waiting(-45, planned_unloading_at=None))
    await _cancel_trip(store, -40)
    assert _dates_alert(store) is AlertStatus.CREATED


async def test_outdated_order_does_not_return_old_phone_of_manager() -> None:
    def waiting(minute: float, phone: str) -> Body:
        order = events.order_event(ORDER, "waiting", at(minute), events.sample_order(TRIP_START))
        order["snapshot"]["manager"]["phone"] = phone  # type: ignore[index]
        return order

    store = InMemoryIngestion()
    await _send(store, waiting(-50, "+375291111111"))
    await _send(store, waiting(-60, "+375292222222"))
    [manager] = [item for item in store.notifications.employees.values() if item.full_name == "Тестовый Менеджер"]
    assert manager.phone == "+375291111111"


async def test_late_waiting_event_does_not_override_open_trip() -> None:
    store = InMemoryIngestion()
    trip = events.sample_trip_snapshot(TRIP_START)
    await _send(store, events.trip_event("trip.opened", "T-100", trip, at(-50)))
    await _send(store, _waiting(-55, planned_loading_at=None))
    assert store.rules.alerts == []


async def test_waiting_order_needs_temperature_unless_mode_is_none() -> None:
    store = InMemoryIngestion()
    await _send(store, _waiting(-60, reefer_mode_code=0))
    assert [alert.dedup_key for alert in store.rules.alerts] == [f"TECH-TRIP-TEMP:order:{ORDER}"]
    await _send(store, _waiting(-50, reefer_mode_code=1, is_reefer=False))
    assert store.rules.alerts[0].status is AlertStatus.AUTO_RESOLVED


async def test_employee_outside_trips_gets_card_and_position() -> None:
    store = InMemoryIngestion()
    assert await _send(store, events.employee_event("3003", TECHNICIAN, at(0))) is IngestionOutcome.ACCEPTED
    [card] = [item for item in store.notifications.employees.values() if item.tabn_hash == "hash:000777"]
    assert (card.full_name, card.active) == ("Тестовый Техник", True)
    assert store.notifications.positions[card.id] == "22"


async def test_dismissed_employee_is_switched_off_and_old_event_does_not_return_him() -> None:
    store = InMemoryIngestion()
    await _send(store, events.employee_event("3003", TECHNICIAN, at(0)))
    await _send(store, events.employee_event("3003", {"active": False}, at(10)))
    await _send(store, events.employee_event("3003", {**TECHNICIAN, "phone": None}, at(5)))
    [card] = [item for item in store.notifications.employees.values() if item.tabn_hash == "hash:000777"]
    assert (card.active, card.phone) == (False, "+375290000000")


async def test_employee_without_tabn_opens_technical_alert() -> None:
    store = InMemoryIngestion()
    await _send(store, events.employee_event("3003", {**TECHNICIAN, "tabn": None}, at(0)))
    assert [alert.type_code for alert in store.rules.alerts] == ["TECH-EMPLOYEE"]
    await _send(store, events.employee_event("3003", {"active": False}, at(10)))
    assert store.rules.alerts[0].status is AlertStatus.AUTO_RESOLVED
