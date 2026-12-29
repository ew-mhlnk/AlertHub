"""PostgreSQL: «мои алерты» для личного кабинета (ТЗ 7.1; D-19). Каждый запрос ограничен назначениями сотрудника."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from alert_hub.adapters.db.alert_context import with_context
from alert_hub.adapters.db.alerts import ALERT_COLUMNS, alert_from_row
from alert_hub.adapters.db.assignments import ASSIGNMENT_COLUMNS, assignment_from_row
from alert_hub.adapters.db.paging import cursor_values, page_of
from alert_hub.application.ports.employee_alerts import EmployeeAlert, EmployeeAlertCounts
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import IdentitySystem

_EMPLOYEE = text("SELECT employee_id FROM external_identities WHERE system = :system AND external_id = :external_id")
_PAGE = text(
    f"SELECT {ALERT_COLUMNS} FROM alerts WHERE EXISTS (SELECT 1 FROM alert_assignments a "
    "  WHERE a.alert_id = alerts.id AND a.employee_id = :employee_id "
    "  AND (cardinality(CAST(:statuses AS text[])) = 0 OR a.status = ANY(CAST(:statuses AS text[])))) "
    "AND (CAST(:after_at AS timestamptz) IS NULL OR (triggered_at, id) < (CAST(:after_at AS timestamptz), :after_id)) "
    "ORDER BY triggered_at DESC, id DESC LIMIT :limit"
)
_ALERT = text(f"SELECT {ALERT_COLUMNS} FROM alerts WHERE id = :alert_id")
_OPEN = "al.status NOT IN ('resolved', 'auto_resolved')"
# Опоздавший алерт без эскалации срока ответа не имеет (late_policy.routing_by_policy).
_HAS_SLA = "(NOT al.late OR ty.late_policy = 'escalate_normally')"
_OVERDUE = f"({_OPEN} AND {_HAS_SLA} AND (a.status = 'timed_out' OR (a.status = 'pending' AND a.sla_deadline < now())))"
# Алерт могли передать другому и вернуть: показываем действующее назначение, а если его нет — последнее.
_MINE = text(
    f"SELECT DISTINCT ON (a.alert_id) {', '.join('a.' + column.strip() for column in ASSIGNMENT_COLUMNS.split(','))}, "
    f"a.opened_at, {_OVERDUE} AS overdue FROM alert_assignments a JOIN alerts al ON al.id = a.alert_id "
    "JOIN alert_types ty ON ty.code = al.type_code "
    "WHERE a.employee_id = :employee_id AND a.alert_id = ANY(:alert_ids) "
    "ORDER BY a.alert_id, a.status IN ('resolved', 'reassigned', 'rejected'), a.created_at DESC"
)
_COUNTS = text(
    "SELECT count(*) AS open, count(*) FILTER (WHERE a.status IN ('pending', 'timed_out')) AS waiting, "
    f"count(*) FILTER (WHERE {_OVERDUE}) AS overdue FROM alert_assignments a JOIN alerts al ON al.id = a.alert_id "
    "JOIN alert_types ty ON ty.code = al.type_code "
    f"WHERE a.employee_id = :employee_id AND a.status NOT IN ('resolved', 'reassigned', 'rejected') AND {_OPEN}"
)
_MARK_OPENED = text(
    "UPDATE alert_assignments SET opened_at = COALESCE(opened_at, now()) "
    "WHERE employee_id = :employee_id AND alert_id = :alert_id RETURNING id"
)


class SqlEmployeeAlerts:
    """Реализация EmployeeAlertQueries: короткое соединение на каждый запрос."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def find_employee(self, system: IdentitySystem, external_id: str) -> UUID | None:
        """id сотрудника по ID во внешней системе."""
        values = {"system": system.value, "external_id": external_id}
        async with self._engine.connect() as connection:
            found: UUID | None = (await connection.execute(_EMPLOYEE, values)).scalar_one_or_none()
        return found

    async def employee_alerts(
        self, employee_id: UUID, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[EmployeeAlert]:
        """Страница алертов сотрудника."""
        values = {"employee_id": employee_id, "statuses": sorted(status.value for status in statuses)}
        async with self._engine.connect() as connection:
            rows = await connection.execute(_PAGE, {**values, **cursor_values(page)})
            items = await _mine(connection, employee_id, [alert_from_row(row) for row in rows])
        return page_of(items, page, lambda entry: (entry.item.alert.triggered_at, entry.item.alert.id))

    async def employee_alert(self, employee_id: UUID, alert_id: UUID) -> EmployeeAlert | None:
        """Алерт, если сотрудник — его получатель."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_ALERT, {"alert_id": alert_id})).first()
            found = [] if row is None else await _mine(connection, employee_id, [alert_from_row(row)])
        return found[0] if found else None

    async def employee_counts(self, employee_id: UUID) -> EmployeeAlertCounts:
        """Счётчик одним запросом: шапка веб-TMS спрашивает его часто."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_COUNTS, {"employee_id": employee_id})).one()
        return EmployeeAlertCounts(row.open, row.waiting, row.overdue)

    async def mark_opened(self, employee_id: UUID, alert_id: UUID) -> bool:
        """Первое открытие остаётся, повтор его не сдвигает."""
        async with self._engine.begin() as connection:
            result = await connection.execute(_MARK_OPENED, {"employee_id": employee_id, "alert_id": alert_id})
            return result.first() is not None


async def _mine(connection: AsyncConnection, employee_id: UUID, alerts: Sequence[Alert]) -> list[EmployeeAlert]:
    values = {"employee_id": employee_id, "alert_ids": [alert.id for alert in alerts]}
    mine = {row.alert_id: row for row in await connection.execute(_MINE, values)}
    return [
        EmployeeAlert(item, assignment_from_row(row), row.opened_at, row.overdue)
        for item in await with_context(connection, alerts)
        if (row := mine.get(item.alert.id)) is not None
    ]
