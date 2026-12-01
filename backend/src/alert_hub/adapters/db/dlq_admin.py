"""PostgreSQL: dlq_messages для разбора дежурным (AGENTS 4, пп. 14, 29)."""

from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.paging import cursor_values, page_of
from alert_hub.application.ports.admin import DlqRecord, DlqStatus
from alert_hub.application.ports.pages import Page, PageRequest

_COLUMNS = "id, source, routing_key, message_id, error, body, received_at, status"
_LIST = text(
    f"SELECT {_COLUMNS} FROM dlq_messages WHERE (CAST(:status AS text) IS NULL OR status = :status) "
    "AND (CAST(:after_at AS timestamptz) IS NULL OR (received_at, id) < (CAST(:after_at AS timestamptz), :after_id)) "
    "ORDER BY received_at DESC, id DESC LIMIT :limit"
)
_LOCK = text(f"SELECT {_COLUMNS} FROM dlq_messages WHERE id = :id FOR UPDATE")
_RESOLVE = text(
    "UPDATE dlq_messages SET status = :status, resolved_at = now(), resolved_by = :resolved_by "
    f"WHERE id = :id RETURNING {_COLUMNS}"
)


class SqlDlqAdmin:
    """Реализация DlqAdmin в транзакции админ-действия."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def list_messages(self, status: DlqStatus | None, page: PageRequest) -> Page[DlqRecord]:
        """Сообщения от новых к старым."""
        values = {"status": None if status is None else status.value, **cursor_values(page)}
        rows = (await self._connection.execute(_LIST, values)).all()
        return page_of([_record(row) for row in rows], page, lambda record: (record.received_at, record.id))

    async def lock(self, message_id: UUID) -> DlqRecord | None:
        """Сообщение под блокировкой строки."""
        row = (await self._connection.execute(_LOCK, {"id": message_id})).first()
        return None if row is None else _record(row)

    async def resolve(self, message_id: UUID, status: DlqStatus, resolved_by: str) -> DlqRecord:
        """Отмечает решение дежурного."""
        values = {"id": message_id, "status": status.value, "resolved_by": resolved_by}
        return _record((await self._connection.execute(_RESOLVE, values)).one())


def _record(row: Row[Any]) -> DlqRecord:
    return DlqRecord(row.id, row.source, row.routing_key, row.message_id, row.error, bytes(row.body),
                     row.received_at, DlqStatus(row.status))  # fmt: skip
