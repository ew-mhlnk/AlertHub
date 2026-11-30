"""Время устройства (AGENTS 4, п. 18) и выбор записей LastSeen (FR-8, FR-9)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from alert_hub.domain.liveness.device_clock import DeviceClockPolicy, is_device_clock_valid
from alert_hub.domain.liveness.seen_sensors import TRACKER_SENSOR, seen_sensors
from alert_hub.domain.models.telemetry import TelemetryKind, TelemetryMessage

RECEIVED = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
POLICY = DeviceClockPolicy(future_tolerance=timedelta(seconds=300), history_limit=timedelta(days=7))


@pytest.mark.parametrize(
    ("recorded_at", "valid"),
    [
        (RECEIVED - timedelta(seconds=2), True),
        (RECEIVED + timedelta(seconds=300), True),  # граница допуска
        (RECEIVED + timedelta(seconds=301), False),  # часы устройства убежали вперёд
        (RECEIVED - timedelta(days=7), True),
        (RECEIVED - timedelta(days=7, seconds=1), False),  # старше хранения PFT
    ],
)
def test_device_clock_check(recorded_at: datetime, valid: bool) -> None:
    assert is_device_clock_valid(recorded_at, RECEIVED, POLICY) is valid


def _message(kind: TelemetryKind, sensors: tuple[str, ...]) -> TelemetryMessage:
    return TelemetryMessage(uuid4(), "U1", 1, RECEIVED, RECEIVED, kind, sensors)


@pytest.mark.parametrize(
    ("kind", "sensors", "expected"),
    [
        (TelemetryKind.TEMPERATURE, ("t1", "t2"), {TRACKER_SENSOR, "t1", "t2"}),
        (TelemetryKind.DOOR, ("door1",), {TRACKER_SENSOR, "door1"}),
        (TelemetryKind.REEFER, (), {TRACKER_SENSOR, "reefer"}),
        (TelemetryKind.POSITION, (), {TRACKER_SENSOR, "position"}),
        (TelemetryKind.SENSOR_FAULT, ("t1",), {TRACKER_SENSOR}),  # «датчик сломан» — не данные датчика
    ],
)
def test_seen_sensors(kind: TelemetryKind, sensors: tuple[str, ...], expected: set[str]) -> None:
    records = seen_sensors(_message(kind, sensors))
    assert {record.sensor for record in records} == expected
    assert all(record.last_recorded_at == RECEIVED for record in records)
