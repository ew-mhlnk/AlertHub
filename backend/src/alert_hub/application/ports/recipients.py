"""Порт матрицы получателей и ролей: кого назначать на алерт (ТЗ 6.1 RecipientRule; FR-30; AGENTS 4, п. 11)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.duty_schedule import DutySchedule
from alert_hub.domain.notifications.recipient_rule import RecipientRule


@dataclass(frozen=True, slots=True)
class RoleMember:
    """Сотрудник роли из role_assignments и его график дежурств (None — в роли всегда).

    schedule_error — график в справочнике записан с ошибкой: такой сотрудник считается дежурным,
    чтобы опечатка администратора не оставила алерт без людей, а ошибку видно в логах (AGENTS 4, п. 11).
    """

    employee_id: UUID
    schedule: DutySchedule | None = None
    schedule_error: str | None = None


class RecipientDirectory(Protocol):
    """Справочник recipient_rules и превращение роли в конкретных сотрудников.

    driver и manager — ответственные рейса из TMS (TripResponsible); остальные роли — справочник
    role_assignments и должности из recipient_roles.
    Возвращаются только активные сотрудники (5.9: уволенный алерт не получает).
    """

    async def rules_for(self, alert_type_code: str) -> Sequence[RecipientRule]:
        """Строки матрицы для типа алерта, по возрастанию уровня."""
        ...

    async def trip_members(self, trip_id: UUID, role: RecipientRole) -> Sequence[UUID]:
        """Сотрудники рейса в роли driver или manager."""
        ...

    async def order_manager(self, tms_order_id: str) -> UUID | None:
        """Активный менеджер заказа, который ещё не в рейсе (D-18)."""
        ...

    async def role_members(self, role: RecipientRole, at: datetime) -> Sequence[RoleMember]:
        """Сотрудники роли в момент at: из role_assignments (valid_from / valid_to) и по должности (D-16).

        Если сотрудник записан в роль явно, действует запись: иначе его график или срок ничего бы не значили.

        График дежурств проверяет RoleResolver, а не адаптер: это бизнес-правило, а не запрос к БД.
        """
        ...

    async def supervisor_of(self, employee_id: UUID) -> UUID | None:
        """Активный руководитель сотрудника (Employee.supervisor_id) — запасной вариант эскалации."""
        ...
