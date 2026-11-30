"""Готовые сообщения PFT для тестов — теми же функциями, что строит заглушка (mocks/pft_mock/messages.py)."""

import json
from datetime import datetime

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from pft_mock import messages

POSITION = messages.Position(53.9, 27.56)


def temperature(
    unit_id: str, seq: int, recorded_at: datetime, origin: TelemetryOrigin = TelemetryOrigin.BROKER
) -> RawTelemetry:
    """telemetry.reading.temperature с двумя камерами (датчики t1, t2); received_at = recorded_at + 2 с."""
    body = messages.temperature(messages.envelope(unit_id, seq, recorded_at, POSITION), {1: 4.2, 2: -18.1})
    return RawTelemetry("telemetry.reading.temperature", json.dumps(body).encode(), origin)


def with_field(raw: RawTelemetry, name: str, value: object) -> RawTelemetry:
    """Та же телеметрия с заменённым полем конверта."""
    document = json.loads(raw.body)
    document[name] = value
    return RawTelemetry(raw.routing_key, json.dumps(document).encode(), raw.origin)


ON_THE_ROAD = messages.Position(53.2, 29.2)


def envelope(
    seq: int, recorded_at: datetime, position: messages.Position = ON_THE_ROAD, unit_id: str = "U1"
) -> dict[str, object]:
    """Конверт сообщения трекера; по умолчанию — U1 в дороге, вне геозон."""
    return messages.envelope(unit_id, seq, recorded_at, position)


def temperature_values(base: dict[str, object], values: dict[int, float]) -> RawTelemetry:
    """telemetry.reading.temperature с заданными температурами камер."""
    return _raw("telemetry.reading.temperature", messages.temperature(base, values))


def trigger_event(kind: str, base: dict[str, object], state: str) -> RawTelemetry:
    """telemetry.event.panic_button или telemetry.event.cargo_alarm."""
    return _raw(f"telemetry.event.{kind}", messages.trigger(base, state))


def door_event(base: dict[str, object], state: str) -> RawTelemetry:
    """telemetry.event.door."""
    return _raw("telemetry.event.door", messages.door(base, state, None))


def _raw(routing_key: str, body: dict[str, object]) -> RawTelemetry:
    return RawTelemetry(routing_key, json.dumps(body).encode(), TelemetryOrigin.BROKER)
