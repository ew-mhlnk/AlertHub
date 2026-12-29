"""PostgreSQL: группа типа и текущий срок ответа для прочитанных алертов (FR-11, FR-40)."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.assignments import ASSIGNMENT_COLUMNS, assignment_from_row
from alert_hub.application.ports.alert_queries import AlertListItem
from alert_hub.domain.alerts.late_policy import routing_by_policy
from alert_hub.domain.alerts.response_deadline import current_deadline
from alert_hub.domain.alerts.statuses import AssignmentStatus, LatePolicy
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import AlertCategory, RecipientRole

_TYPES = text("SELECT code, title, category, late_policy FROM alert_types WHERE code = ANY(:codes)")
_ASSIGNMENTS = text(
    f"SELECT {ASSIGNMENT_COLUMNS} FROM alert_assignments WHERE alert_id = ANY(:alert_ids) "
    "ORDER BY created_at, level, id"
)
_NAMES = text("SELECT id, full_name FROM employees WHERE id = ANY(:ids)")


async def with_context(connection: AsyncConnection, alerts: Sequence[Alert]) -> list[AlertListItem]:
    """Строки списка: три запроса на страницу, а не по запросу на алерт."""
    if not alerts:
        return []
    types = {
        row.code: (AlertCategory(row.category), LatePolicy(row.late_policy), row.title)
        for row in await connection.execute(_TYPES, {"codes": list({alert.type_code for alert in alerts})})
    }
    assignments: dict[UUID, list[AlertAssignment]] = {alert.id: [] for alert in alerts}
    for row in await connection.execute(_ASSIGNMENTS, {"alert_ids": list(assignments)}):
        assignments[row.alert_id].append(assignment_from_row(row))
    managers = await _manager_names(connection, assignments)
    items = []
    for alert in alerts:
        category, policy, title = types[alert.type_code]
        deadline = current_deadline(alert.status, assignments[alert.id], routing_by_policy(policy, alert.late))
        items.append(AlertListItem(alert, category, deadline, title, managers.get(alert.id)))
    return items


async def _manager_names(
    connection: AsyncConnection, assignments: Mapping[UUID, Sequence[AlertAssignment]]
) -> dict[UUID, str | None]:
    """Алерт → имя менеджера. Переданный другому алерт числится за тем, кому его передали."""
    managers = {
        alert_id: item.employee_id
        for alert_id, items in assignments.items()
        for item in items
        if item.role == RecipientRole.MANAGER and item.status is not AssignmentStatus.REASSIGNED
    }
    rows = await connection.execute(_NAMES, {"ids": list(set(managers.values()))})
    names = {row.id: row.full_name for row in rows}
    return {alert_id: names.get(employee_id) for alert_id, employee_id in managers.items()}
