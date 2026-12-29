"""PostgreSQL: матрица recipient_rules и превращение роли в сотрудников (FR-30; AGENTS 4, п. 11).

Только активные и не псевдонимизированные сотрудники: уволенный алерт не получает (5.9; AGENTS 4, п. 23).
График дежурств адаптер только читает и разбирает; кто на смене, решает RoleResolver.
Фильтр по филиалу (role_assignments.branch) не применяется: у рейса и алерта пока нет филиала (AGENTS 11.1).
"""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.recipients import RoleMember
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.duty_schedule import DutyScheduleError, parse_duty_schedule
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
    "SELECT a.employee_id, a.duty_schedule FROM role_assignments a JOIN employees e ON e.id = a.employee_id "
    "WHERE a.role = :role AND (a.valid_from IS NULL OR a.valid_from <= :at) "
    f"AND (a.valid_to IS NULL OR a.valid_to > :at) AND {_ACTIVE_EMPLOYEE} "
    "UNION ALL SELECT e.id, NULL::jsonb FROM recipient_roles r "
    "JOIN employees e ON e.position_code = ANY(r.position_codes) "
    f"WHERE r.code = :role AND {_ACTIVE_EMPLOYEE} AND NOT EXISTS "
    "(SELECT 1 FROM role_assignments own WHERE own.role = r.code AND own.employee_id = e.id) ORDER BY employee_id"
)
_ORDER_MANAGER = text(
    "SELECT e.id FROM tms_orders o JOIN employees e ON e.id = o.manager_id "
    f"WHERE o.tms_order_id = :tms_order_id AND {_ACTIVE_EMPLOYEE}"
)
_SUPERVISOR = text(
    "SELECT e.id FROM employees s JOIN employees e ON e.id = s.supervisor_id "
    f"WHERE s.id = :employee_id AND {_ACTIVE_EMPLOYEE}"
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

    async def order_manager(self, tms_order_id: str) -> UUID | None:
        """Менеджер заказа вне рейса, если он активен."""
        row = (await self._connection.execute(_ORDER_MANAGER, {"tms_order_id": tms_order_id})).first()
        return None if row is None else UUID(str(row.id))

    async def role_members(self, role: RecipientRole, at: datetime) -> Sequence[RoleMember]:
        """Сотрудники роли, действующие в момент at, с графиками дежурств (у одного может быть несколько строк)."""
        rows = await self._connection.execute(_ROLE_MEMBERS, {"role": role.value, "at": at})
        return [_member(row) for row in rows]

    async def supervisor_of(self, employee_id: UUID) -> UUID | None:
        """Руководитель, если он есть и активен."""
        row = (await self._connection.execute(_SUPERVISOR, {"employee_id": employee_id})).first()
        return None if row is None else UUID(str(row.id))


def _member(row: Row[Any]) -> RoleMember:
    raw = row.duty_schedule
    if raw is None:
        return RoleMember(row.employee_id)
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict):
        return RoleMember(row.employee_id, schedule_error="duty_schedule должен быть JSON-объектом")
    try:
        return RoleMember(row.employee_id, parse_duty_schedule(raw))
    except DutyScheduleError as error:
        return RoleMember(row.employee_id, schedule_error=str(error))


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
