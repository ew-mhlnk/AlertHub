"""События TmsBridge: рейс, повторный прогон правил, опоздания, отмена заказа (ТЗ 5.7; FR-13; AGENTS 4, п. 20)."""

from dataclasses import replace
from datetime import timedelta

from alert_hub.application.ports.telemetry import RawTelemetry
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.domain.alerts.statuses import AlertStatus, LatePolicy
from alert_hub.domain.models.enums import ReeferMode
from alert_hub.domain.models.trip import LEG_CANCELLED, TRIP_CANCELLED
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import TRIP_START, at, leg, trip
from helpers.rules_stack import process_telemetry, process_trip_event, reevaluate
from helpers.telemetry_messages import envelope, temperature_values, with_field
from helpers.trip_events import TRAILER, order_cancelled, trip_event


def _store() -> InMemoryIngestion:
    store = InMemoryIngestion()
    store.rules.trailer_units[TRAILER] = "U1"
    return store


def _out_of_range(first_minute: int, last_minute: int, back_after: int | None) -> list[RawTelemetry]:
    """Камера 1 вне диапазона (+9 °C) с минуты 0 до back_after, потом норма."""
    return [
        temperature_values(envelope(seq, at(minute)), {1: 4.0 if back_after and minute >= back_after else 9.0})
        for seq, minute in enumerate(range(first_minute, last_minute + 1, 2), start=1)
    ]


async def _send(store: InMemoryIngestion, messages: list[RawTelemetry]) -> None:
    use_case = process_telemetry(store)
    for raw in messages:
        await use_case.execute(raw)


async def _open_trip(store: InMemoryIngestion) -> IngestionOutcome:
    return await process_trip_event(store).execute(trip_event("trip.opened", TRIP_START, at(-60)))


async def test_trip_opened_saves_trip_with_unit_period_from_planned_start() -> None:
    store = _store()
    assert await _open_trip(store) is IngestionOutcome.ACCEPTED
    saved = store.rules.trips["T-100"]
    assert [(period.unit_id, period.valid_from, period.valid_to) for period in saved.unit_periods] == [
        ("U1", TRIP_START, None)
    ]
    [leg] = saved.legs
    assert leg.reefer_mode is ReeferMode.CONTINUOUS
    assert [item.temp_max for item in leg.criteria] == [6, -16]
    assert len(leg.geofences[0].polygon) == 32


async def test_duplicate_trip_event_is_skipped() -> None:
    store = _store()
    await _open_trip(store)
    assert await _open_trip(store) is IngestionOutcome.DUPLICATE


async def test_older_snapshot_is_ignored() -> None:
    store = _store()
    await _open_trip(store)
    stored = store.rules.trips["T-100"]
    older = trip_event("trip.updated", TRIP_START - timedelta(hours=1), at(-90))
    assert await process_trip_event(store).execute(older) is IngestionOutcome.ACCEPTED
    assert store.rules.trips["T-100"] == stored


async def test_trip_opened_reruns_rules_over_earlier_readings() -> None:
    store = _store()
    await _send(store, _out_of_range(0, 20, back_after=None))
    assert store.rules.alerts == []  # рейса ещё нет — температуру сравнить не с чем
    await _open_trip(store)
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.triggered_at, alert.late) == ("FR-1", at(10), False)
    await _open_trip(store)  # повтор события ничего не дублирует
    assert len(store.rules.alerts) == 1


async def test_late_violation_is_escalated_normally_by_default() -> None:
    store = _store()
    await _send(store, _out_of_range(0, 40, back_after=20))
    await _open_trip(store)
    [alert] = store.rules.alerts
    assert alert.late
    assert alert.status is AlertStatus.CREATED  # опоздавший алерт не закрывается показаниями (FR-13)
    assert ("late_policy", "escalate_normally") in store.rules.timeline[0].details


async def test_late_violation_closed_on_creation_with_report_policy() -> None:
    store = _store()
    fr1 = store.rules.alert_types["FR-1"]
    store.rules.alert_types["FR-1"] = replace(fr1, late_policy=LatePolicy.AUTO_RESOLVE_WITH_REPORT)
    await _send(store, _out_of_range(0, 40, back_after=20))
    await _open_trip(store)
    [alert] = store.rules.alerts
    assert alert.late and alert.status is AlertStatus.AUTO_RESOLVED
    assert store.rules.events_of(alert) == ["created", "auto_resolved"]


async def test_order_cancelled_closes_alerts_of_the_order_and_cancels_trip() -> None:
    store = _store()
    await _open_trip(store)
    await _send(store, _out_of_range(0, 20, back_after=None))
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.CREATED
    assert await process_trip_event(store).execute(order_cancelled(at(25))) is IngestionOutcome.ACCEPTED
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED
    assert ("reason", "order_cancelled") in store.rules.timeline[-1].details
    cancelled = store.rules.trips["T-100"]
    assert cancelled.status == TRIP_CANCELLED
    assert cancelled.legs[0].status == LEG_CANCELLED


async def test_order_cancelled_for_unknown_trip_is_accepted() -> None:
    store = _store()
    assert await process_trip_event(store).execute(order_cancelled(at(0))) is IngestionOutcome.ACCEPTED
    assert store.rules.trips == {}


async def test_invalid_trip_event_goes_to_dlq_with_tech_alert() -> None:
    store = _store()
    broken = with_field(trip_event("trip.opened", TRIP_START, at(-60)), "tms_trip_id", 42)
    assert await process_trip_event(store).execute(broken) is IngestionOutcome.REJECTED
    assert store.dead_letters[0].source == "tms"
    [alert] = store.rules.alerts
    assert alert.dedup_key == "TECH-DLQ:tms:trip.opened"


async def test_trailer_without_unit_saves_trip_without_periods() -> None:
    store = InMemoryIngestion()
    await _open_trip(store)
    assert store.rules.trips["T-100"].unit_periods == ()


async def test_trip_closed_closes_unit_period() -> None:
    store = _store()
    await _open_trip(store)
    await process_trip_event(store).execute(trip_event("trip.closed", TRIP_START, at(-30)))
    saved = store.rules.trips["T-100"]
    assert saved.status == "closed"
    assert saved.unit_periods[0].valid_to is not None


async def test_rerun_checks_completed_leg_of_multi_leg_trip() -> None:
    store = _store()
    # 20 минут вне диапазона в первом задании, потом выезд из его выгрузки (at(30)) и норма во втором.
    readings = [
        temperature_values(envelope(seq, at(minute)), {1: 9.0 if minute < 24 else 4.0})
        for seq, minute in enumerate(range(0, 62, 2), start=1)
    ]
    await _send(store, readings)
    first = leg(sequence=1, completed_at=at(30))
    second = leg(sequence=2, tms_leg_id="880002", tms_order_id="660002")
    multi_leg = trip(first, second)
    store.rules.trips[multi_leg.tms_trip_id] = multi_leg
    await reevaluate(store).execute(store.unit_of_work(), multi_leg)
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.criteria_snapshot.tms_leg_id) == ("FR-1", "880001")
