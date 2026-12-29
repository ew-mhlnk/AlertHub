"""RoleResolver: роль из матрицы → конкретные сотрудники на момент назначения (FR-30, FR-40; AGENTS 4, п. 11).

driver и manager — ответственные рейса или заказа из TMS; остальные роли — справочник role_assignments с графиком
дежурств и сотрудники, чья должность указана у роли (D-16).
Если по роли никого не нашли, при эскалации берётся руководитель того, кто не ответил (Employee.supervisor_id) —
только как запасной вариант.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog

from alert_hub.application.ports.recipients import RecipientDirectory, RoleMember
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.recipient_rule import TRIP_ROLES

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RoleQuery:
    """Кого ищем: роль для алерта на момент at. escalated_from — сотрудник, от которого идёт эскалация."""

    alert: Alert
    role: RecipientRole
    at: datetime
    escalated_from: UUID | None = None


class RoleResolver:
    """Превращает роль в список сотрудников. Без состояния: всё читает через порт в текущей транзакции."""

    async def members(self, directory: RecipientDirectory, query: RoleQuery) -> Sequence[UUID]:
        """Сотрудники роли (без повторов). Пусто — никого: решение, что делать, принимает вызывающий сценарий."""
        found = await self._by_role(directory, query)
        if found or query.escalated_from is None:
            return found
        supervisor = await directory.supervisor_of(query.escalated_from)
        if supervisor is None:
            return ()
        logger.warning("role_resolved_to_supervisor", alert_id=str(query.alert.id), role=query.role.value)
        return (supervisor,)

    async def _by_role(self, directory: RecipientDirectory, query: RoleQuery) -> Sequence[UUID]:
        if query.role in TRIP_ROLES:
            if query.alert.trip_id is None:
                return await _order_manager(directory, query)
            return await directory.trip_members(query.alert.trip_id, query.role)
        members = await directory.role_members(query.role, query.at)
        return _on_duty(members, query)


async def _order_manager(directory: RecipientDirectory, query: RoleQuery) -> Sequence[UUID]:
    # Заказ ещё не в рейсе: водителя у него нет, а менеджер известен из самого заказа (D-18).
    order_id = query.alert.criteria_snapshot.tms_order_id
    if order_id is None or query.role != RecipientRole.MANAGER:
        return ()
    manager = await directory.order_manager(order_id)
    return () if manager is None else (manager,)


def _on_duty(members: Sequence[RoleMember], query: RoleQuery) -> tuple[UUID, ...]:
    # У сотрудника может быть несколько строк role_assignments (например, две смены): хватит одной подходящей.
    on_duty: dict[UUID, None] = {}
    for member in members:
        if member.schedule_error is not None:
            logger.error("duty_schedule_invalid", role=query.role.value, error=member.schedule_error)
            on_duty[member.employee_id] = None
        elif member.schedule is None or member.schedule.is_on_duty(query.at):
            on_duty[member.employee_id] = None
    return tuple(on_duty)
