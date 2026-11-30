"""PostgreSQL: матрица recipient_rules и превращение роли в сотрудников (FR-30; AGENTS 4, п. 11).

Только активные и не псевдонимизированные сотрудники: уволенный алерт не получает (5.9; AGENTS 4, п. 23).
Фильтры role_assignments по филиалу и графику дежурств подключает RoleResolver этапа 4.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule

_ACTIVE_EMPLOYEE = "e.active AND e.pseudonymized_at IS NULL"
_RULES = text(
    "SELECT alert_type_code, level, role, sla_sec, reaction_required, channels, fallback_channel "
    "FROM recipient_rules WHERE alert_type_code = :code ORDER BY level, role"
)
_TRIP_MEMBERS = text(
    "SELECT DISTINCT r.employee_id FROM trip_responsibles r JOIN employees e ON e.id = r.employee_id "
    f"WHERE r.trip_id = :trip_id AND r.role = :role AND {_ACTIVE_EMPLOYEE} ORDER BY r.employee_id"
)
_ROLE_MEMBERS = text(
    "SELECT DISTINCT a.employee_id FROM role_assignments a JOIN employees e ON e.id = a.employee_id "
    "WHERE a.role = :role AND (a.valid_from IS NULL OR a.valid_from <= :at) "
    f"AND (a.valid_to IS NULL OR a.valid_to > :at) AND {_ACTIVE_EMPLOYEE} ORDER BY a.employee_id"
)


class SqlRecipients:
    """Реализация RecipientDirectory."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def rules_for(self, alert_type_code: str) -> Sequence[RecipientRule]:
        """Строки матрицы для типа по возрастанию уровня."""
        return [_rule(row) for row in await self._connection.execute(_RULES, {"code": alert_type_code})]

    async def trip_members(self, trip_id: UUID, role: RecipientRole) -> Sequence[UUID]:
        """Водитель или менеджер рейса."""
        rows = await self._connection.execute(_TRIP_MEMBERS, {"trip_id": trip_id, "role": role.value})
        return [row.employee_id for row in rows]

    async def role_members(self, role: RecipientRole, at: datetime) -> Sequence[UUID]:
        """Сотрудники роли, действующие в момент at."""
        rows = await self._connection.execute(_ROLE_MEMBERS, {"role": role.value, "at": at})
        return [row.employee_id for row in rows]


def _rule(row: Row[Any]) -> RecipientRule:
    return RecipientRule(
        alert_type_code=row.alert_type_code,
        level=row.level,
        role=RecipientRole(row.role),
        sla_sec=row.sla_sec,
        reaction_required=row.reaction_required,
        channels=tuple(Channel(channel) for channel in row.channels),
        fallback_channel=None if row.fallback_channel is None else Channel(row.fallback_channel),
    )
