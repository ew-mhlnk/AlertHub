"""PostgreSQL: получатели алерта с оптимистичной блокировкой по version (FR-31, FR-35, FR-40; AGENTS 9.2)."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.alerts import AlertConcurrencyError
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.models.enums import Channel, RecipientRole

_COLUMNS = (
    "id, alert_id, employee_id, level, required, status, sla_deadline, reacted_at, reacted_via, comment, "
    "reassigned_from_id, version, role, sla_sec, channels, fallback_channel, escalated_at"
)
ASSIGNMENT_COLUMNS = _COLUMNS
"""Колонки для чтения в других адаптерах (adapters/db/alert_queries.py)."""
_GET = text(f"SELECT {_COLUMNS} FROM alert_assignments WHERE id = :id")
_LIST = text(f"SELECT {_COLUMNS} FROM alert_assignments WHERE alert_id = :alert_id ORDER BY created_at, level, id")
_INSERT = text(
    "INSERT INTO alert_assignments (id, alert_id, employee_id, level, required, status, sla_deadline, reacted_at, "
    "reacted_via, comment, reassigned_from_id, version, role, sla_sec, channels, fallback_channel, escalated_at) "
    "VALUES (:id, :alert_id, :employee_id, :level, :required, :status, :sla_deadline, :reacted_at, :reacted_via, "
    ":comment, :reassigned_from_id, :version, :role, :sla_sec, :channels, :fallback_channel, :escalated_at)"
)
_UPDATE = text(
    "UPDATE alert_assignments SET status = :status, reacted_at = :reacted_at, reacted_via = :reacted_via, "
    "comment = :comment, escalated_at = :escalated_at, version = version + 1 "
    "WHERE id = :id AND version = :version RETURNING version"
)


class SqlAssignments:
    """Реализация AssignmentRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def get_assignment(self, assignment_id: UUID) -> AlertAssignment | None:
        """Назначение по id."""
        row = (await self._connection.execute(_GET, {"id": assignment_id})).first()
        return None if row is None else assignment_from_row(row)

    async def list_assignments(self, alert_id: UUID) -> Sequence[AlertAssignment]:
        """Получатели алерта в порядке назначения."""
        return [assignment_from_row(row) for row in await self._connection.execute(_LIST, {"alert_id": alert_id})]

    async def add_assignment(self, assignment: AlertAssignment) -> None:
        """Новый получатель. Второй активный того же сотрудника не даст вставить уникальный индекс."""
        await self._connection.execute(_INSERT, _parameters(assignment))

    async def save_assignment(self, assignment: AlertAssignment) -> AlertAssignment:
        """Сохраняет реакцию; чужое изменение между чтением и записью — AlertConcurrencyError."""
        parameters = {
            "id": assignment.id,
            "status": assignment.status.value,
            "reacted_at": assignment.reacted_at,
            "reacted_via": assignment.reacted_via,
            "comment": assignment.comment,
            "escalated_at": assignment.escalated_at,
            "version": assignment.version,
        }
        row = (await self._connection.execute(_UPDATE, parameters)).first()
        if row is None:
            raise AlertConcurrencyError(f"Назначение {assignment.id} изменено параллельно")
        assignment.version = row.version
        return assignment


def _parameters(assignment: AlertAssignment) -> dict[str, Any]:
    return {
        "id": assignment.id,
        "alert_id": assignment.alert_id,
        "employee_id": assignment.employee_id,
        "level": assignment.level,
        "required": assignment.required,
        "status": assignment.status.value,
        "sla_deadline": assignment.sla_deadline,
        "reacted_at": assignment.reacted_at,
        "reacted_via": assignment.reacted_via,
        "comment": assignment.comment,
        "reassigned_from_id": assignment.reassigned_from_id,
        "version": assignment.version,
        "role": None if assignment.role is None else assignment.role.value,
        "sla_sec": assignment.sla_sec,
        "channels": [channel.value for channel in assignment.channels],
        "fallback_channel": None if assignment.fallback_channel is None else assignment.fallback_channel.value,
        "escalated_at": assignment.escalated_at,
    }


def assignment_from_row(row: Row[Any]) -> AlertAssignment:
    return AlertAssignment(
        id=row.id,
        alert_id=row.alert_id,
        employee_id=row.employee_id,
        level=row.level,
        required=row.required,
        status=AssignmentStatus(row.status),
        sla_deadline=row.sla_deadline,
        reacted_at=row.reacted_at,
        reacted_via=row.reacted_via,
        comment=row.comment,
        reassigned_from_id=row.reassigned_from_id,
        version=row.version,
        role=None if row.role is None else RecipientRole(row.role),
        sla_sec=row.sla_sec,
        channels=tuple(Channel(channel) for channel in row.channels),
        fallback_channel=None if row.fallback_channel is None else Channel(row.fallback_channel),
        escalated_at=row.escalated_at,
    )
