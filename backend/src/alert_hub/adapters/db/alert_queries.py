"""PostgreSQL: чтение алертов для API — фильтры, карточка, журнал, «мои алерты» (ТЗ 7.1, 7.2).

Запросы статические: пустой фильтр отключается условием «параметр IS NULL», а не склейкой строк SQL.
Страницы — по ключу (время, id), см. application/ports/pages.py. Берём limit + 1 строку: лишняя говорит,
что есть следующая страница.
"""

import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, TextClause, text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.alert_context import with_context
from alert_hub.adapters.db.alert_evidence_reads import load_evidence
from alert_hub.adapters.db.alerts import ALERT_COLUMNS, alert_from_row
from alert_hub.adapters.db.assignments import ASSIGNMENT_COLUMNS, assignment_from_row
from alert_hub.adapters.db.paging import cursor_values
from alert_hub.adapters.db.recipients import SqlRecipients
from alert_hub.application.ports.alert_queries import (
    AlertFilter,
    AlertListItem,
    AlertView,
    EvidenceRecord,
    RecipientView,
)
from alert_hub.application.ports.pages import Page, PageCursor, PageRequest
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, AssignmentStatus
from alert_hub.domain.journal.timeline import ActorType, TimelineEntry
from alert_hub.domain.models.enums import IdentitySystem

_NEWEST_FIRST = (
    "AND (CAST(:after_at AS timestamptz) IS NULL OR (triggered_at, id) < (CAST(:after_at AS timestamptz), :after_id)) "
    "ORDER BY triggered_at DESC, id DESC LIMIT :limit"
)
_LIST = text(
    f"SELECT {ALERT_COLUMNS} FROM alerts WHERE (cardinality(CAST(:statuses AS text[])) = 0 "
    "  OR status = ANY(CAST(:statuses AS text[]))) "
    "AND (cardinality(CAST(:categories AS text[])) = 0 "
    "  OR type_code IN (SELECT code FROM alert_types WHERE category = ANY(CAST(:categories AS text[])))) "
    "AND (CAST(:severity AS text) IS NULL OR severity = :severity) "
    "AND (CAST(:type_code AS text) IS NULL OR type_code = :type_code) "
    "AND (CAST(:tms_trip_id AS text) IS NULL OR trip_id = (SELECT id FROM trips WHERE tms_trip_id = :tms_trip_id)) "
    "AND (CAST(:unit_id AS text) IS NULL OR unit_id = :unit_id) "
    "AND (CAST(:late AS boolean) IS NULL OR late = :late) "
    "AND (CAST(:triggered_from AS timestamptz) IS NULL OR triggered_at >= :triggered_from) "
    "AND (CAST(:triggered_to AS timestamptz) IS NULL OR triggered_at < :triggered_to) " + _NEWEST_FIRST
)
_EMPLOYEE_ALERTS = text(
    f"SELECT {ALERT_COLUMNS} FROM alerts WHERE EXISTS (SELECT 1 FROM alert_assignments a "
    "  WHERE a.alert_id = alerts.id AND a.employee_id = :employee_id "
    "  AND (cardinality(CAST(:statuses AS text[])) = 0 OR a.status = ANY(CAST(:statuses AS text[])))) " + _NEWEST_FIRST
)
_GET = text(f"SELECT {ALERT_COLUMNS} FROM alerts WHERE id = :id")
_RECIPIENTS = text(
    f"SELECT {', '.join('a.' + column.strip() for column in ASSIGNMENT_COLUMNS.split(','))}, e.full_name "
    "FROM alert_assignments a LEFT JOIN employees e ON e.id = a.employee_id "
    "WHERE a.alert_id = :alert_id ORDER BY a.created_at, a.level, a.id"
)
_TIMELINE = text(
    "SELECT id, alert_id, event, payload, actor_type, actor_id, recorded_at FROM alert_timeline "
    "WHERE alert_id = :alert_id AND (CAST(:after_at AS timestamptz) IS NULL "
    "  OR (recorded_at, id) > (CAST(:after_at AS timestamptz), :after_id)) "
    "ORDER BY recorded_at, id LIMIT :limit"
)
_EMPLOYEE = text("SELECT employee_id FROM external_identities WHERE system = :system AND external_id = :external_id")


class SqlAlertQueries:
    """Реализация AlertQueries: короткое соединение на каждый запрос, без блокировок."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def list_alerts(self, alert_filter: AlertFilter, page: PageRequest) -> Page[AlertListItem]:
        """Страница алертов по фильтру, от новых к старым."""
        values = {
            "statuses": sorted(status.value for status in alert_filter.statuses),
            "categories": sorted(category.value for category in alert_filter.categories),
            "severity": None if alert_filter.severity is None else alert_filter.severity.value,
            "type_code": alert_filter.type_code,
            "tms_trip_id": alert_filter.tms_trip_id,
            "unit_id": alert_filter.unit_id,
            "late": alert_filter.late,
            "triggered_from": alert_filter.triggered_from,
            "triggered_to": alert_filter.triggered_to,
        }
        return await self._alert_page(_LIST, values, page)

    async def employee_alerts(
        self, employee_id: UUID, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[AlertListItem]:
        """Алерты, где сотрудник — получатель."""
        values = {"employee_id": employee_id, "statuses": sorted(status.value for status in statuses)}
        return await self._alert_page(_EMPLOYEE_ALERTS, values, page)

    async def get_view(self, alert_id: UUID) -> AlertView | None:
        """Карточка алерта с получателями, их именами и следующими уровнями эскалации."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_GET, {"id": alert_id})).first()
            if row is None:
                return None
            alert = alert_from_row(row)
            recipients = (await connection.execute(_RECIPIENTS, {"alert_id": alert_id})).all()
            item = (await with_context(connection, [alert]))[0]
            rules = await SqlRecipients(connection).rules_for(alert.type_code)
        views = [RecipientView(assignment_from_row(row), row.full_name) for row in recipients]
        reached = max((view.assignment.level for view in views), default=-1)
        is_open = alert.status not in CLOSED_ALERT_STATUSES
        return AlertView(item, tuple(views), tuple(rule for rule in rules if is_open and rule.level > reached))

    async def evidence(self, alert_id: UUID) -> EvidenceRecord | None:
        """Показания и место срабатывания алерта."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_GET, {"id": alert_id})).first()
            return None if row is None else await load_evidence(connection, alert_from_row(row))

    async def timeline(self, alert_id: UUID, page: PageRequest) -> Page[TimelineEntry]:
        """Страница журнала по времени записи."""
        values = {"alert_id": alert_id, **cursor_values(page)}
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_TIMELINE, values)).all()
        entries = [_entry(row) for row in rows[: page.limit]]
        has_more = len(rows) > page.limit
        last = entries[-1] if has_more else None
        return Page(entries, None if last is None else PageCursor(last.recorded_at, last.id))

    async def find_employee(self, system: IdentitySystem, external_id: str) -> UUID | None:
        """id сотрудника по ID во внешней системе."""
        values = {"system": system.value, "external_id": external_id}
        async with self._engine.connect() as connection:
            found: UUID | None = (await connection.execute(_EMPLOYEE, values)).scalar_one_or_none()
        return found

    async def _alert_page(self, query: TextClause, values: dict[str, Any], page: PageRequest) -> Page[AlertListItem]:
        async with self._engine.connect() as connection:
            rows = (await connection.execute(query, {**values, **cursor_values(page)})).all()
            alerts = [alert_from_row(row) for row in rows[: page.limit]]
            items = await with_context(connection, alerts)
        last = alerts[-1] if len(rows) > page.limit else None
        return Page(items, None if last is None else PageCursor(last.triggered_at, last.id))


def _entry(row: Row[Any]) -> TimelineEntry:
    payload = json.loads(row.payload) if isinstance(row.payload, str) else row.payload
    details = _details(payload)
    return TimelineEntry(
        id=row.id,
        alert_id=row.alert_id,
        event=row.event,
        recorded_at=row.recorded_at,
        actor_type=ActorType(row.actor_type),
        actor_id=row.actor_id,
        details=details,
    )


def _details(payload: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(payload, dict):
        return ()
    pairs: Sequence[tuple[str, str]] = [(str(key), str(value)) for key, value in payload.items()]
    return tuple(pairs)
