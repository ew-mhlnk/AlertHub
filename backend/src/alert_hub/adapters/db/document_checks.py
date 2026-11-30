"""PostgreSQL: прошлые проверки документов и открытые рейсы для ежесуточной проверки (ТЗ 5.8; FR-5, FR-6)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

# Список документов пишется в payload записи журнала (created / violation_repeated) — отдельной копии нет.
_LATEST_DOCUMENTS = text(
    "SELECT payload ->> 'documents' AS documents FROM alert_timeline "
    "WHERE alert_id = :alert_id AND payload ->> 'documents' IS NOT NULL ORDER BY recorded_at DESC LIMIT 1"
)
_OPEN_TRIPS = text("SELECT tms_trip_id FROM trips WHERE status = 'open' ORDER BY planned_start")


class SqlDocumentChecks:
    """Реализация DocumentChecksReader."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def latest_documents(self, alert_id: UUID) -> str | None:
        """Последний записанный в журнал алерта список проблемных документов."""
        row = (await self._connection.execute(_LATEST_DOCUMENTS, {"alert_id": alert_id})).first()
        return None if row is None else str(row.documents)

    async def open_trip_ids(self) -> Sequence[str]:
        """Номера TMS открытых рейсов."""
        rows = (await self._connection.execute(_OPEN_TRIPS)).all()
        return [row.tms_trip_id for row in rows]
