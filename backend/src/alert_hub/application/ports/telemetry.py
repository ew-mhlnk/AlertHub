"""Порты приёма телеметрии PFT: проверка по контракту и учёт отбракованных сообщений (ТЗ 5.2; AGENTS 3, п. 4)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from alert_hub.domain.models.telemetry import TelemetryMessage


class InvalidTelemetryError(Exception):
    """Сообщение не прошло проверку по contracts/pft-telemetry.schema.json или имеет неизвестный major версии.

    reason — понятная причина для разбора DLQ; message_id — если его удалось прочитать из тела.
    """

    def __init__(self, reason: str, message_id: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.message_id = message_id


class TelemetryParser(Protocol):
    """Проверяет сырое сообщение по JSON Schema и превращает его в TelemetryMessage."""

    def parse(self, routing_key: str, body: bytes) -> TelemetryMessage:
        """Возвращает сообщение или бросает InvalidTelemetryError с понятной причиной."""
        ...


class TelemetryOrigin(StrEnum):
    """Откуда пришло сообщение: из брокера (push) или дозапросом через REST (pull, 5.3)."""

    BROKER = "broker"
    REST = "rest"


@dataclass(frozen=True, slots=True)
class RawTelemetry:
    """Сообщение в сыром виде: так оно приходит и из брокера, и из REST PFT."""

    routing_key: str
    body: bytes
    origin: TelemetryOrigin = TelemetryOrigin.BROKER


@dataclass(frozen=True, slots=True)
class DeadLetter:
    """Отбракованное сообщение для таблицы dlq_messages (AGENTS 4, пп. 14, 29)."""

    source: str
    routing_key: str
    message_id: str | None
    error: str
    body: bytes


class DeadLetterRecorder(Protocol):
    """Учёт отбракованных сообщений. Разбор — вручную через /dlq/messages (этап 7)."""

    async def record(self, dead_letter: DeadLetter) -> None:
        """Сохраняет сообщение в текущей транзакции."""
        ...
