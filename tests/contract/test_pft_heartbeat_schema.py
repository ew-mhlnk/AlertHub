"""Heartbeat PFT (ТЗ 5.1, п. 5): заглушка шлёт то, что принимает Alert Hub; битое сообщение уходит в DLQ (FR-7)."""

import json
from datetime import UTC, datetime

import pytest

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.heartbeat_parser import HEARTBEAT_ROUTING_KEY, JsonSchemaHeartbeatParser
from alert_hub.application.ports.telemetry import InvalidTelemetryError
from helpers.contracts import CONTRACTS_DIR
from pft_mock import messages

PARSER = JsonSchemaHeartbeatParser(PftContract(CONTRACTS_DIR))
SENT_AT = datetime(2026, 11, 30, 12, 0, 1, tzinfo=UTC)


def test_mock_heartbeat_matches_contract_and_keeps_time_zone() -> None:
    body = json.dumps(messages.heartbeat(SENT_AT)).encode()
    assert PARSER.parse(HEARTBEAT_ROUTING_KEY, body) == SENT_AT


@pytest.mark.parametrize(
    ("routing_key", "body"),
    [
        (HEARTBEAT_ROUTING_KEY, b"not json"),
        (HEARTBEAT_ROUTING_KEY, b'{"schema_version": "1.0"}'),
        ("pft.telemetry.temperature", json.dumps(messages.heartbeat(SENT_AT)).encode()),
    ],
)
def test_broken_heartbeat_is_rejected(routing_key: str, body: bytes) -> None:
    with pytest.raises(InvalidTelemetryError):
        PARSER.parse(routing_key, body)
