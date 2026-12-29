"""Гигиена заказа (D-14): просьбы заполнить даты, координаты точек, режим и диапазон."""

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import Any

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import apply_event
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.trip import TripCriteria
from helpers import rules_fakes
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import TRIP_START, at, leg
from helpers.rules_stack import process_trip_event
from tms_mock import events

Snapshot = dict[str, Any]


def _event(minute: float, change: Callable[[Snapshot], None], trip_id: str = "T-100") -> RawTelemetry:
    snapshot: Snapshot = events.sample_trip_snapshot(TRIP_START)
    change(snapshot)
    changed_at: datetime = at(minute)
    kind = "trip.closed" if snapshot.get("closed_at") else "trip.updated"
    body = events.trip_event(kind, trip_id, snapshot, changed_at)
    return RawTelemetry(kind, json.dumps(body).encode(), TelemetryOrigin.BROKER)


def _no_change(_snapshot: Snapshot) -> None:
    return None


def _no_dates(snapshot: Snapshot) -> None:
    snapshot["legs"][0]["planned_unloading_at"] = None


def _no_coordinates(snapshot: Snapshot) -> None:
    snapshot["legs"][0]["unloading_point"].update(lat=None, lon=None)


async def test_missing_date_asks_manager_and_names_the_order() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(_event(-60, _no_dates))
    [alert] = store.rules.alerts
    assert alert.dedup_key == "TECH-TRIP-DATES:order:660001"
    assert alert.criteria_snapshot.tms_order_id == "660001"
    await process_trip_event(store).execute(_event(-50, _no_change))
    assert store.rules.alerts[0].status is AlertStatus.AUTO_RESOLVED


async def test_date_field_absent_in_old_events_is_not_a_gap() -> None:
    def drop(snapshot: Snapshot) -> None:
        del snapshot["legs"][0]["planned_loading_at"]

    store = InMemoryIngestion()
    await process_trip_event(store).execute(_event(-60, drop))
    assert store.rules.alerts == []


async def test_accepted_request_closes_when_the_field_is_filled() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(_event(-60, _no_dates))
    notified = apply_event(store.rules.alerts[0], AlertEvent.NOTIFIED, at(-59))
    store.rules.alerts[0] = apply_event(notified, AlertEvent.ACKNOWLEDGED, at(-58))
    await process_trip_event(store).execute(_event(-50, _no_dates))
    assert store.rules.alerts[0].status is AlertStatus.ACKNOWLEDGED  # поле всё ещё пустое
    await process_trip_event(store).execute(_event(-40, _no_change))
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED
    assert store.rules.events_of(alert)[-1] == "cause_fixed"


async def test_point_without_coordinates_is_asked_once_for_all_trips() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(_event(-60, _no_coordinates, "T-1"))
    await process_trip_event(store).execute(_event(-59, _no_coordinates, "T-2"))
    [alert] = store.rules.alerts
    assert alert.dedup_key == "TECH-TRIP-POINT:point:502"
    await process_trip_event(store).execute(_event(-50, _no_change, "T-2"))
    assert store.rules.alerts[0].status is AlertStatus.AUTO_RESOLVED


async def test_unselected_point_is_asked_until_trip_is_closed() -> None:
    def unselected(snapshot: Snapshot) -> None:
        snapshot["legs"][0]["loading_point"] = None

    def closed(snapshot: Snapshot) -> None:
        unselected(snapshot)
        snapshot["closed_at"] = snapshot["planned_end"]

    store = InMemoryIngestion()
    await process_trip_event(store).execute(_event(-60, unselected))
    assert store.rules.alerts[0].dedup_key == "TECH-TRIP-POINT:point:660001:loading"
    await process_trip_event(store).execute(_event(-50, closed))
    assert store.rules.alerts[0].status is AlertStatus.AUTO_RESOLVED


async def test_check_applies_from_its_date_only(monkeypatch: Any) -> None:
    since = replace(rules_fakes.RULES_PARAMETERS, order_hygiene_from={"TECH-TRIP-DATES": TRIP_START})
    monkeypatch.setattr(rules_fakes, "RULES_PARAMETERS", since)
    store = InMemoryIngestion()  # заказ в снимке создан за сутки до TRIP_START
    await process_trip_event(store).execute(_event(-60, _no_dates))
    assert store.rules.alerts == []


def test_empty_mode_or_setpoint_without_range_is_a_gap() -> None:
    assert leg(reefer_mode=None).temperature_missing
    assert leg(criteria=(TripCriteria(1, 0, 0, 5, None),)).temperature_missing
    assert not leg(reefer_mode=None, is_reefer=False).temperature_missing


def test_zero_setpoint_outside_range_is_empty_field() -> None:
    assert not TripCriteria(1, 2, 6, 0, None).setpoint_set
    assert TripCriteria(1, -2, 2, 0, None).setpoint_set
