"""PostgreSQL: dlq_messages для разбора дежурным (AGENTS 4, пп. 14, 29)."""

from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.sorted_pages import ListSpec, by_rank, by_text, by_time, list_queries, read_page
from alert_hub.application.ports.admin import DlqRecord, DlqSort, DlqStatus
from alert_hub.application.ports.pages import Page, PageRequest

_COLUMNS = "id, source, routing_key, message_id, error, body, received_at, status"
_LIST = list_queries(
    ListSpec(
        columns=_COLUMNS,
        source="FROM dlq_messages WHERE (CAST(:status AS text) IS NULL OR status = :status)",
        time="received_at",
        sorts={
            DlqSort.RECEIVED_AT: by_time("received_at"),
            DlqSort.SOURCE: by_text("source"),
            DlqSort.ERROR: by_text("left(error, 100)"),
            DlqSort.STATUS: by_rank("status", list(DlqStatus)),
        },
    )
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
        """Сообщения; без сортировки — от новых к старым."""
        values = {"status": None if status is None else status.value}
        rows, next_cursor = await read_page(self._connection, _LIST, values, page)
        return Page([_record(row) for row in rows], next_cursor)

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
