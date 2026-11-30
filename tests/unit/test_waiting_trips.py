"""Рейс пришёл раньше своего трекера: повторный поиск трекера и TECH-TRIP-UNIT (ТЗ 5.6, 5.7; AGENTS 4, пп. 4, 20).

Гонка при старте: trip.opened обработан до первой синхронизации реестра PFT, find_by_trailer вернул None.
"""

from dataclasses import replace
from uuid import uuid4

from alert_hub.application.ports.pft import PftUnit
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind
from alert_hub.application.use_cases.bind_waiting_trips import CheckWaitingTrips
from alert_hub.application.use_cases.sync_units_registry import SyncUnitsRegistry, SyncUnitsRegistryDependencies
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.binding.unit_periods import attach_found_unit, is_waiting_for_unit
from alert_hub.domain.models.trip import TripUnitPeriod
from helpers.ingestion_fakes import NOW, FixedClock, FixedParameters, InMemoryIngestion
from helpers.pft_fakes import FakePft
from helpers.rules_builders import TRIP_START, at, trip
from helpers.rules_stack import process_telemetry, process_trip_event, rules_services
from helpers.telemetry_messages import envelope, temperature_values
from helpers.trip_events import trip_event

PLATE = "АА1234-7"  # госномер прицепа в снимке заглушки TMS


async def _sync_registry(store: InMemoryIngestion, units: list[PftUnit]) -> None:
    dependencies = SyncUnitsRegistryDependencies(
        store.unit_of_work, FakePft(units=units), FixedParameters(), FixedClock(), rules_services(store).waiting_trips
    )
    await SyncUnitsRegistry(dependencies).execute(ClaimedJob(uuid4(), JobKind.RECONCILE, NOW, 1, 3, {}))


async def _scheduled_check(store: InMemoryIngestion) -> None:
    check = CheckWaitingTrips(rules_services(store).waiting_trips, FixedParameters(), FixedClock())
    follow_up = await check.execute(ClaimedJob(uuid4(), JobKind.RECONCILE, NOW, 1, 3, {"scope": "waiting_trips"}))
    assert follow_up is not None and follow_up.dedup_key == "reconcile:waiting_trips"


async def _out_of_range_readings(store: InMemoryIngestion) -> None:
    use_case = process_telemetry(store)
    for seq, minute in enumerate(range(0, 22, 2), start=1):
        await use_case.execute(temperature_values(envelope(seq, at(minute)), {1: 9.0}))


async def test_trip_opened_before_registry_is_bound_by_registry_sync_and_rerun() -> None:
    store = InMemoryIngestion()
    await _out_of_range_readings(store)
    await process_trip_event(store).execute(trip_event("trip.opened", TRIP_START, at(-60)))
    waiting = store.rules.trips["T-100"]
    assert waiting.unit_periods == ()
    assert (waiting.tms_trailer_id, waiting.trailer_plate) == ("4001", PLATE)

    await _sync_registry(store, [PftUnit("U1", PLATE)])

    bound = store.rules.trips["T-100"]
    assert bound.unit_periods == (TripUnitPeriod("U1", TRIP_START, None),)
    # Показания, пришедшие до того, как трекер стал известен, тоже проверены (AGENTS 4, п. 20).
    assert [alert.type_code for alert in store.rules.alerts] == ["FR-1"]


async def test_trip_without_unit_raises_tech_alert_once_and_closes_it_when_unit_found() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(trip_event("trip.opened", TRIP_START, at(-60)))
    await _scheduled_check(store)
    await _scheduled_check(store)
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.dedup_key) == ("TECH-TRIP-UNIT", "TECH-TRIP-UNIT:trip:T-100")
    assert alert.trip_id == store.rules.trips["T-100"].id
    assert store.rules.events_of(alert) == ["created"]  # повторная проверка журнал не засоряет

    store.rules.trailer_units["4001"] = "U7"  # сопоставление прицепа завели в справочнике
    await _scheduled_check(store)
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED
    assert store.rules.trips["T-100"].unit_periods[0].unit_id == "U7"


async def test_trip_update_with_found_unit_closes_tech_alert() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(trip_event("trip.opened", TRIP_START, at(-60)))
    await _scheduled_check(store)
    store.rules.trailer_units["4001"] = "U1"
    await process_trip_event(store).execute(trip_event("trip.updated", TRIP_START, at(-30)))
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED


async def test_registry_sync_does_not_raise_tech_alert() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(trip_event("trip.opened", TRIP_START, at(-60)))
    await _sync_registry(store, [PftUnit("U9", "OTHER")])
    assert store.rules.alerts == []
    assert store.rules.trips["T-100"].unit_periods == ()


def test_found_unit_starts_after_last_closed_period() -> None:
    recoupled = replace(trip(), unit_periods=(TripUnitPeriod("U1", TRIP_START, at(5)),), tms_trailer_id="4001")
    assert is_waiting_for_unit(recoupled)
    bound = attach_found_unit(recoupled, "U2")
    assert bound.unit_periods[-1] == TripUnitPeriod("U2", at(5), None)
    assert not is_waiting_for_unit(bound)


def test_trip_without_periods_gets_unit_from_planned_start() -> None:
    empty = replace(trip(), unit_periods=())
    assert not is_waiting_for_unit(empty)  # прицеп неизвестен — искать нечего
    assert not is_waiting_for_unit(replace(empty, tms_trailer_id="4001", status="closed"))
    assert attach_found_unit(empty, "U2").unit_periods == (TripUnitPeriod("U2", TRIP_START, None),)
