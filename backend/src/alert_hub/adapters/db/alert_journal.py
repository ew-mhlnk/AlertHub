"""PostgreSQL: журнал алерта и доказательства нарушения — только добавление (ТЗ 6.2; AGENTS 3, п. 12; 4, пп. 16, 31)."""

import json
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.reading import Reading

_APPEND_TIMELINE = text(
    "INSERT INTO alert_timeline (id, alert_id, event, payload, actor_type, actor_id, recorded_at) "
    "VALUES (:id, :alert_id, :event, CAST(:payload AS jsonb), :actor_type, :actor_id, :recorded_at)"
)
_APPEND_EVIDENCE = text(
    "INSERT INTO alert_evidence (id, alert_id, recorded_at, received_at, compartment, sensor, numeric_value, "
    "state_value, message_id) VALUES (gen_random_uuid(), :alert_id, :recorded_at, :received_at, :compartment, "
    ":sensor, :numeric_value, :state_value, :message_id)"
)


class SqlTimeline:
    """Реализация TimelineWriter. Методов изменения нет, а права БД и триггер запрещают UPDATE/DELETE."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def append(self, entry: TimelineEntry) -> None:
        """Добавляет запись журнала."""
        await self._connection.execute(
            _APPEND_TIMELINE,
            {
                "id": entry.id,
                "alert_id": entry.alert_id,
                "event": entry.event,
                "payload": json.dumps(dict(entry.details), ensure_ascii=False),
                "actor_type": entry.actor_type.value,
                "actor_id": entry.actor_id,
                "recorded_at": entry.recorded_at,
            },
        )


class SqlEvidence:
    """Реализация EvidenceWriter: таблица alert_evidence."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def append(self, alert_id: UUID, readings: Sequence[Reading]) -> None:
        """Добавляет показания пачкой."""
        if not readings:
            return
        await self._connection.execute(
            _APPEND_EVIDENCE,
            [
                {
                    "alert_id": alert_id,
                    "recorded_at": reading.recorded_at,
                    "received_at": reading.received_at,
                    "compartment": reading.compartment,
                    "sensor": reading.sensor,
                    "numeric_value": reading.numeric_value,
                    "state_value": reading.state_value,
                    "message_id": reading.message_id,
                }
                for reading in readings
            ],
        )
