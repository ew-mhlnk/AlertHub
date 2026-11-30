"""PostgreSQL: дедупликация по message_id, учёт DLQ и LastSeen (ТЗ 6.2, NFR-2; AGENTS 4, пп. 14, 25; 9.2)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.telemetry import DeadLetter
from alert_hub.domain.models.unit import LastSeen

_REGISTER = text(
    "INSERT INTO processed_messages (message_id, message_time, source) "
    "VALUES (:message_id, :message_time, :source) ON CONFLICT DO NOTHING RETURNING message_id"
)

_RECORD_DEAD_LETTER = text(
    "INSERT INTO dlq_messages (source, routing_key, message_id, error, body) "
    "VALUES (:source, :routing_key, :message_id, :error, :body)"
)

# GREATEST: сброс кэша от разных реплик в любом порядке не откатит время назад.
_SAVE_LAST_SEEN = text(
    "INSERT INTO last_seen (unit_id, sensor, last_recorded_at, last_received_at) "
    "VALUES (:unit_id, :sensor, :last_recorded_at, :last_received_at) "
    "ON CONFLICT (unit_id, sensor) DO UPDATE SET "
    "last_recorded_at = GREATEST(last_seen.last_recorded_at, EXCLUDED.last_recorded_at), "
    "last_received_at = GREATEST(last_seen.last_received_at, EXCLUDED.last_received_at)"
)


class SqlProcessedMessages:
    """Реализация ProcessedMessageRegistry. Источник (pft / tms / api) задаётся при создании."""

    def __init__(self, connection: AsyncConnection, source: str) -> None:
        self._connection = connection
        self._source = source

    async def register(self, message_id: UUID, message_time: datetime) -> bool:
        """Атомарная вставка: True — сообщение новое, False — дубль (AGENTS 9.2)."""
        result = await self._connection.execute(
            _REGISTER, {"message_id": message_id, "message_time": message_time, "source": self._source}
        )
        return result.first() is not None


class SqlDeadLetters:
    """Реализация DeadLetterRecorder: таблица dlq_messages."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def record(self, dead_letter: DeadLetter) -> None:
        """Сохраняет отбракованное сообщение как есть, с причиной."""
        await self._connection.execute(
            _RECORD_DEAD_LETTER,
            {
                "source": dead_letter.source,
                "routing_key": dead_letter.routing_key,
                "message_id": dead_letter.message_id,
                "error": dead_letter.error,
                "body": dead_letter.body,
            },
        )


class SqlLastSeenStore:
    """Реализация LastSeenStore: таблица last_seen."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def save_newer(self, records: Sequence[LastSeen]) -> None:
        """Сохраняет записи пачкой; старое время не затирает новое."""
        if not records:
            return
        await self._connection.execute(
            _SAVE_LAST_SEEN,
            [
                {
                    "unit_id": record.unit_id,
                    "sensor": record.sensor,
                    "last_recorded_at": record.last_recorded_at,
                    "last_received_at": record.last_received_at,
                }
                for record in records
            ],
        )
