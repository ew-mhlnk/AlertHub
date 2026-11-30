"""Проверка сообщений PFT по контракту (5.2; AGENTS 3, п. 4; 4, п. 28): что принимается, а что уходит в DLQ."""

import json
from datetime import UTC, datetime

import pytest

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.application.ports.telemetry import InvalidTelemetryError
from alert_hub.domain.models.telemetry import TelemetryKind
from helpers.contracts import CONTRACTS_DIR
from helpers.telemetry_messages import temperature, with_field
from pft_mock import messages

PARSER = JsonSchemaTelemetryParser(PftContract(CONTRACTS_DIR))
T0 = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)


def test_valid_temperature_is_parsed_with_sensors() -> None:
    raw = temperature("U1", 42, T0)
    message = PARSER.parse(raw.routing_key, raw.body)
    assert (message.unit_id, message.seq, message.kind) == ("U1", 42, TelemetryKind.TEMPERATURE)
    assert message.recorded_at == T0
    assert message.sensors == ("t1", "t2")


def test_door_event_reports_its_sensor() -> None:
    body = messages.door(messages.envelope("U1", 1, T0, messages.Position(53.9, 27.5)), "open", None)
    message = PARSER.parse("telemetry.event.door", json.dumps(body).encode())
    assert message.kind is TelemetryKind.DOOR
    assert message.sensors == ("door1",)


def test_same_major_with_unknown_field_is_accepted() -> None:
    # Тот же major: неизвестные поля игнорируются (AGENTS 4, п. 28).
    raw = with_field(with_field(temperature("U1", 1, T0), "schema_version", "1.7"), "firmware", "x")
    assert PARSER.parse(raw.routing_key, raw.body).seq == 1


def test_unknown_major_is_rejected_with_message_id() -> None:
    raw = with_field(temperature("U1", 1, T0), "schema_version", "2.0")
    with pytest.raises(InvalidTelemetryError) as rejected:
        PARSER.parse(raw.routing_key, raw.body)
    assert rejected.value.message_id == json.loads(raw.body)["message_id"]
    assert "schema_version" in rejected.value.reason


@pytest.mark.parametrize(
    ("routing_key", "body"),
    [
        ("telemetry.reading.humidity", b"{}"),  # неизвестный тип
        ("pft.heartbeat", b"{}"),  # heartbeat не телеметрия трекера
        ("telemetry.reading.temperature", b"not json"),
        ("telemetry.reading.temperature", b"[1, 2]"),
        ("telemetry.reading.temperature", b"\xff\xfe"),
    ],
)
def test_broken_messages_are_rejected(routing_key: str, body: bytes) -> None:
    with pytest.raises(InvalidTelemetryError):
        PARSER.parse(routing_key, body)


def test_local_time_without_z_is_rejected() -> None:
    # Все даты в UTC с суффиксом Z (NFR-6).
    raw = with_field(temperature("U1", 1, T0), "recorded_at", "2026-11-30T13:00:00+03:00")
    with pytest.raises(InvalidTelemetryError, match="recorded_at"):
        PARSER.parse(raw.routing_key, raw.body)
