"""Менеджер не выставил температуру в заказе (D-9; ТЗ 4.1.1): в TMS это 0..0.

Правила FR-1 и FR-1a по такой камере молчат (иначе ложные алерты на любые реальные +5 °C), а менеджер рейса
получает TECH-TRIP-TEMP «поставь температуру». Алерт закрывается сам, когда снимок придёт с температурой.
"""

import json
from datetime import datetime

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.reading import Signal
from alert_hub.domain.models.trip import TripCriteria
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr01_temperature import TemperatureRule
from alert_hub.domain.rules.fr01a_setpoint import SetpointRule
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import TRIP_START, at, binding, context, leg, reading, settings, temperatures
from helpers.rules_stack import process_trip_event
from tms_mock import events

EMPTY = (TripCriteria(1, 0, 0, 0, None), TripCriteria(2, 0, 0, 0, None))
FILLED = [{"compartment": 1, "setpoint": 4, "temp_min": 2, "temp_max": 6}]
ZEROS = [{"compartment": 1, "setpoint": 0, "temp_min": 0, "temp_max": 0}]


def test_zero_range_is_not_set_but_range_touching_zero_is() -> None:
    assert not TripCriteria(1, 0, 0, 0, None).range_set
    assert not TripCriteria(1, None, None, None, None).range_set
    assert TripCriteria(1, 0, 4, 2, None).range_set
    assert TripCriteria(1, -2, 0, -1, None).range_set


def test_zero_setpoint_counts_only_with_range() -> None:
    assert not TripCriteria(1, 0, 0, 0, None).setpoint_set
    assert TripCriteria(1, -2, 2, 0, None).setpoint_set  # настоящий режим 0 °C
    assert TripCriteria(1, 0, 0, 5, None).setpoint_set


def test_leg_without_any_temperature_is_missing() -> None:
    assert leg(criteria=EMPTY).temperature_missing
    assert leg(criteria=()).temperature_missing
    # Вторая камера пустая — это однокамерный прицеп, а не забытый заказ.
    assert not leg(criteria=(TripCriteria(1, 2, 6, 4, None), TripCriteria(2, 0, 0, 0, None))).temperature_missing
    assert not leg(criteria=EMPTY, is_reefer=False).temperature_missing
    assert not leg(criteria=EMPTY, status="cancelled").temperature_missing
    assert not leg(criteria=EMPTY, completed_at=at(0)).temperature_missing


def test_fr1_ignores_zero_range() -> None:
    readings = temperatures(1, {0: 5.0, 30: 5.0})
    decisions = evaluate(TemperatureRule(), context(readings, settings(10, 10), binding(leg(criteria=EMPTY))))
    assert [decision.episode for decision in decisions if decision.episode is not None] == []


def test_fr1a_ignores_zero_setpoint_without_range() -> None:
    readings = [reading(Signal.SETPOINT, minute, compartment=1, numeric_value=4.0) for minute in (0, 60)]
    decisions = evaluate(SetpointRule(), context(readings, settings(30, 0), binding(leg(criteria=EMPTY))))
    assert [decision.episode for decision in decisions if decision.episode is not None] == []


def _trip_event(event: str, compartments: list[dict[str, int]], changed_minute: int) -> RawTelemetry:
    snapshot = events.sample_trip_snapshot(TRIP_START)
    snapshot["legs"][0]["compartments"] = compartments  # type: ignore[index]
    changed_at: datetime = at(changed_minute)
    body = events.trip_event(event, "T-100", snapshot, changed_at)
    return RawTelemetry(event, json.dumps(body).encode(), TelemetryOrigin.BROKER)


def _temperature_alerts(store: InMemoryIngestion) -> list[object]:
    return [alert for alert in store.rules.alerts if alert.type_code == "TECH-TRIP-TEMP"]


async def test_manager_is_asked_to_set_temperature_and_alert_closes_when_set() -> None:
    store = InMemoryIngestion()
    use_case = process_trip_event(store)
    await use_case.execute(_trip_event("trip.opened", ZEROS, -60))
    await use_case.execute(_trip_event("trip.updated", ZEROS, -50))  # повтор той же проблемы — тот же алерт
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.dedup_key) == ("TECH-TRIP-TEMP", "TECH-TRIP-TEMP:order:660001")
    assert alert.criteria_snapshot.tms_trip_id == "T-100"  # номер рейса попадёт в текст уведомления
    assert store.rules.events_of(alert) == ["created"]

    await use_case.execute(_trip_event("trip.updated", FILLED, -40))
    [alert] = store.rules.alerts
    assert alert.status is AlertStatus.AUTO_RESOLVED


async def test_trip_with_temperature_raises_nothing() -> None:
    store = InMemoryIngestion()
    await process_trip_event(store).execute(_trip_event("trip.opened", FILLED, -60))
    assert _temperature_alerts(store) == []


async def test_closed_trip_resolves_temperature_alert() -> None:
    store = InMemoryIngestion()
    use_case = process_trip_event(store)
    await use_case.execute(_trip_event("trip.opened", ZEROS, -60))
    await use_case.execute(_trip_event("trip.closed", ZEROS, -30))
    [alert] = _temperature_alerts(store)
    assert alert.status is AlertStatus.AUTO_RESOLVED  # type: ignore[attr-defined]
