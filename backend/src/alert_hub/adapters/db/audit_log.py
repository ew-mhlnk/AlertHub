"""PostgreSQL: журнал административных действий audit_log — только добавление (AGENTS 4, пп. 21, 22, 31)."""

import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.audit import AuditRecord

_APPEND = text(
    "INSERT INTO audit_log (id, actor_type, actor_id, action, target_type, target_id, reason, details) VALUES "
    "(gen_random_uuid(), :actor_type, :actor_id, :action, :target_type, :target_id, :reason, CAST(:details AS jsonb))"
)


class SqlAuditLog:
    """Реализация AuditLogWriter."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def append(self, record: AuditRecord) -> None:
        """Добавляет запись. Системное действие без id пишется как actor_id = system."""
        await self._connection.execute(
            _APPEND,
            {
                "actor_type": record.actor.type.value,
                "actor_id": record.actor.id or record.actor.type.value,
                "action": record.action,
                "target_type": record.target_type,
                "target_id": record.target_id,
                "reason": record.reason,
                "details": json.dumps(dict(record.details), ensure_ascii=False),
            },
        )
