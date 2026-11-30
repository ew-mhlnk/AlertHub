"""Проверка heartbeat PFT по JSON Schema (pft-telemetry.schema.json, heartbeatMessage; ТЗ 5.1, п. 5; 5.2)."""

import json
from datetime import datetime
from typing import Any

from jsonschema.exceptions import best_match

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.application.ports.telemetry import InvalidTelemetryError

HEARTBEAT_ROUTING_KEY = "pft.heartbeat"


class JsonSchemaHeartbeatParser:
    """Реализация HeartbeatParser. Битое сообщение — InvalidTelemetryError: оно уходит в DLQ (AGENTS 3, п. 4)."""

    def __init__(self, contract: PftContract) -> None:
        self._validator = contract.validator_for_routing_key(HEARTBEAT_ROUTING_KEY)

    def parse(self, routing_key: str, body: bytes) -> datetime:
        """Время отправки heartbeat."""
        if routing_key != HEARTBEAT_ROUTING_KEY or self._validator is None:
            raise InvalidTelemetryError(f"Неизвестный routing key {routing_key}")
        document = _decode(body)
        problem = best_match(self._validator.iter_errors(document))
        if problem is not None:
            location = "/".join(str(part) for part in problem.absolute_path) or "(корень)"
            message_id = document.get("message_id") if isinstance(document, dict) else None
            raise InvalidTelemetryError(f"{location}: {problem.message}", _text_or_none(message_id))
        return datetime.fromisoformat(document["sent_at"])


def _decode(body: bytes) -> Any:
    try:
        return json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidTelemetryError(f"Тело не JSON: {error}") from error


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) else None
