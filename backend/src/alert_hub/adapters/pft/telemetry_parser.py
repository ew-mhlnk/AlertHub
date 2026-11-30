"""Проверка сообщения PFT по JSON Schema и разбор в TelemetryMessage (ТЗ 5.2; AGENTS 3, п. 4; 4, п. 28)."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from jsonschema.exceptions import best_match

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.reading_extractor import Envelope, extract_readings
from alert_hub.application.ports.telemetry import InvalidTelemetryError
from alert_hub.domain.models.telemetry import TelemetryKind, TelemetryMessage

_ROUTING_KEY_PREFIXES = ("telemetry.reading.", "telemetry.event.")


class JsonSchemaTelemetryParser:
    """Реализация TelemetryParser по contracts/pft-telemetry.schema.json.

    Неизвестный routing key, битый JSON, нарушение схемы и другой major версии — всё это
    InvalidTelemetryError: такое сообщение повторять бессмысленно, оно уходит в DLQ.
    """

    def __init__(self, contract: PftContract) -> None:
        self._contract = contract

    def parse(self, routing_key: str, body: bytes) -> TelemetryMessage:
        """Проверяет сообщение и возвращает его конверт с датчиками."""
        kind = _kind_of(routing_key)
        validator = self._contract.validator_for_routing_key(routing_key)
        if validator is None:
            raise InvalidTelemetryError(f"Неизвестный routing key {routing_key}")
        document = _decode(body)
        problem = best_match(validator.iter_errors(document))
        if problem is not None:
            location = "/".join(str(part) for part in problem.absolute_path) or "(корень)"
            raise InvalidTelemetryError(f"{location}: {problem.message}", _message_id_of(document))
        envelope = Envelope(
            message_id=UUID(document["message_id"]),
            unit_id=document["unit_id"],
            recorded_at=datetime.fromisoformat(document["recorded_at"]),
            received_at=datetime.fromisoformat(document["received_at"]),
            lat=_coordinate(document["lat"]),
            lon=_coordinate(document["lon"]),
        )
        return TelemetryMessage(
            message_id=envelope.message_id,
            unit_id=envelope.unit_id,
            seq=document["seq"],
            recorded_at=envelope.recorded_at,
            received_at=envelope.received_at,
            kind=kind,
            sensors=_sensors_of(kind, document["payload"]),
            lat=envelope.lat,
            lon=envelope.lon,
            readings=extract_readings(kind, envelope, document["payload"]),
        )


def _kind_of(routing_key: str) -> TelemetryKind:
    for prefix in _ROUTING_KEY_PREFIXES:
        if routing_key.startswith(prefix):
            try:
                return TelemetryKind(routing_key.removeprefix(prefix))
            except ValueError:
                break
    raise InvalidTelemetryError(f"Неизвестный routing key {routing_key}")


def _decode(body: bytes) -> dict[str, Any]:
    try:
        document = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidTelemetryError(f"Тело не является JSON: {error}") from error
    if not isinstance(document, dict):
        raise InvalidTelemetryError("Тело должно быть JSON-объектом")
    return document


def _message_id_of(document: dict[str, Any]) -> str | None:
    message_id = document.get("message_id")
    if isinstance(message_id, str):
        return message_id[:64]
    return None


def _sensors_of(kind: TelemetryKind, payload: dict[str, Any]) -> tuple[str, ...]:
    # Схема уже проверена, поэтому поля есть там, где их требует контракт.
    if kind is TelemetryKind.TEMPERATURE:
        return tuple(str(item["sensor"]) for item in payload["compartments"])
    if kind in (TelemetryKind.DOOR, TelemetryKind.SENSOR_FAULT):
        return (str(payload["sensor"]),)
    return ()


def _coordinate(value: float | int | None) -> float | None:
    return None if value is None else float(value)
