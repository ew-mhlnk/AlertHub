"""Ход рейса по событиям TMS: «убыл» с выгрузки, отмена и возврат рейса, рейс без прицепа (D-10, D-11, D-13)."""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.binding.trip_binding import bind
from alert_hub.domain.models.trip import LEG_CANCELLED, LEG_PENDING, TRIP_CANCELLED, TRIP_OPEN
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import TRIP_START, at
from helpers.rules_stack import process_telemetry, process_trip_event
from helpers.telemetry_messages import envelope, temperature_values
from helpers.trip_events import TRAILER, order_cancelled
from shared.clock import to_contract_time
from tms_mock import events

Snapshot = dict[str, Any]


def _store() -> InMemoryIngestion:
    store = InMemoryIngestion()
    store.rules.trailer_units[TRAILER] = "U1"
    return store


def _raw(event: str, snapshot: Snapshot, changed_at: datetime) -> RawTelemetry:
    body = events.trip_event(event, "T-100", snapshot, changed_at)
    return RawTelemetry(event, json.dumps(body).encode(), TelemetryOrigin.BROKER)


async def _apply(
    store: InMemoryIngestion, event: str, minute: float, change: Callable[[Snapshot], object] = lambda _: None
) -> None:
    snapshot: Snapshot = events.sample_trip_snapshot(TRIP_START)
    change(snapshot)
    assert await process_trip_event(store).execute(_raw(event, snapshot, at(minute))) is IngestionOutcome.ACCEPTED


async def _cancel(store: InMemoryIngestion, minute: float) -> None:
    raw = _raw("trip.cancelled", {"cancelled_at": to_contract_time(at(minute))}, at(minute))
    assert await process_trip_event(store).execute(raw) is IngestionOutcome.ACCEPTED


async def _overheat(store: InMemoryIngestion) -> None:
    for seq, minute in enumerate(range(0, 21, 2), start=1):
        await process_telemetry(store).execute(temperature_values(envelope(seq, at(minute)), {1: 9.0}))


def _two_orders(snapshot: Snapshot) -> None:
    second = {**snapshot["legs"][0], "tms_leg_id": "880002", "tms_order_id": "660002", "sequence": 2}
    snapshot["legs"].append(second)


async def test_driver_departed_from_unloading_switches_to_next_order() -> None:
    def departed(snapshot: Snapshot) -> None:
        _two_orders(snapshot)
        snapshot["legs"][0]["unloaded_at"] = to_contract_time(at(10))

    store = _store()
    await _apply(store, "trip.opened", -60, _two_orders)
    await _apply(store, "trip.updated", 11, departed)
    trip = store.rules.trips["T-100"]
    before, after = bind(trip, "U1", at(9)), bind(trip, "U1", at(12))
    assert before is not None and before.leg is not None and before.leg.tms_order_id == "660001"
    assert after is not None and after.leg is not None and after.leg.tms_order_id == "660002"


async def test_trip_without_trailer_is_accepted_silently() -> None:
    store = _store()
    await _apply(store, "trip.opened", -60, lambda snapshot: snapshot.update(trailer=None))
    trip = store.rules.trips["T-100"]
    assert (trip.tms_trailer_id, trip.unit_periods, trip.status) == (None, (), TRIP_OPEN)
    assert store.rules.alerts == []


async def test_cancelled_trip_stops_control_and_closes_alerts() -> None:
    store = _store()
    await _apply(store, "trip.opened", -60)
    await _overheat(store)
    await _cancel(store, 25)
    trip = store.rules.trips["T-100"]
    assert trip.status == TRIP_CANCELLED
    assert trip.unit_periods[0].valid_to == at(25)
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED
    assert ("reason", "trip_cancelled") in store.rules.timeline[-1].details


async def test_cancelled_event_older_than_snapshot_is_ignored() -> None:
    store = _store()
    await _apply(store, "trip.opened", -60)
    await _cancel(store, -70)
    assert store.rules.trips["T-100"].status == TRIP_OPEN


async def test_reopened_trip_is_controlled_again() -> None:
    store = _store()
    await _apply(store, "trip.opened", -60)
    await _apply(store, "trip.closed", -40, lambda snapshot: snapshot.update(closed_at=to_contract_time(at(-41))))
    await _apply(store, "trip.opened", -20)
    trip = store.rules.trips["T-100"]
    assert trip.status == TRIP_OPEN
    assert [(period.valid_from, period.valid_to) for period in trip.unit_periods][1:] == [(at(-20), None)]


async def test_order_cancellation_can_be_undone_by_newer_snapshot() -> None:
    store = _store()
    await _apply(store, "trip.opened", -60, _two_orders)
    await process_trip_event(store).execute(order_cancelled(at(-50)))
    assert store.rules.trips["T-100"].legs[0].status == LEG_CANCELLED
    await _apply(store, "trip.updated", -40, _two_orders)
    assert store.rules.trips["T-100"].legs[0].status == LEG_PENDING
    # Запоздавшая старая отмена уже ничего не меняет.
    await process_trip_event(store).execute(order_cancelled(at(-45)))
    assert store.rules.trips["T-100"].legs[0].status == LEG_PENDING


async def test_order_removed_from_trip_closes_its_alerts() -> None:
    def moved(snapshot: Snapshot) -> None:
        snapshot["legs"][0].update(tms_leg_id="880009", tms_order_id="660009")

    store = _store()
    await _apply(store, "trip.opened", -60)
    await _overheat(store)
    await _apply(store, "trip.updated", 25, moved)
    first = store.rules.alerts[0]
    assert first.status is AlertStatus.AUTO_RESOLVED
    assert ("reason", "order_removed") in [item for entry in store.rules.timeline for item in entry.details]
