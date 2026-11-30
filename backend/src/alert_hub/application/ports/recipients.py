"""Порт матрицы получателей и ролей: кого назначать на алерт (ТЗ 6.1 RecipientRule; FR-30; AGENTS 4, п. 11)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule


class RecipientDirectory(Protocol):
    """Справочник recipient_rules и превращение роли в конкретных сотрудников.

    driver и manager — ответственные рейса из TMS (TripResponsible); dispatcher, security, tech, admin —
    справочник role_assignments. Возвращаются только активные сотрудники (5.9: уволенный алерт не получает).
    """

    async def rules_for(self, alert_type_code: str) -> Sequence[RecipientRule]:
        """Строки матрицы для типа алерта, по возрастанию уровня."""
        ...

    async def trip_members(self, trip_id: UUID, role: RecipientRole) -> Sequence[UUID]:
        """Сотрудники рейса в роли driver или manager."""
        ...

    async def role_members(self, role: RecipientRole, at: datetime) -> Sequence[UUID]:
        """Сотрудники роли из role_assignments, действующие в момент at."""
        ...
