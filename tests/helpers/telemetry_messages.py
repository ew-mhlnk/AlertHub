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
