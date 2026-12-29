"""Порт «мои алерты»: список, карточка, счётчик и отметка об открытии для личного кабинета (ТЗ 7.1; D-19)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.alert_queries import AlertListItem
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class EmployeeAlert:
    """Алерт глазами получателя: сам алерт и моё назначение. overdue — срок моего ответа прошёл, ответа нет."""

    item: AlertListItem
    assignment: AlertAssignment
    opened_at: datetime | None
    overdue: bool


@dataclass(frozen=True, slots=True)
class EmployeeAlertCounts:
    """Счётчик кабинета: открытые, ждущие моего ответа (с просроченными) и просроченные."""

    open: int
    waiting: int
    overdue: int


class EmployeeAlertQueries(Protocol):
    """Алерты, где сотрудник — получатель. Чужие сюда не попадают."""

    async def find_employee(self, system: IdentitySystem, external_id: str) -> UUID | None:
        """id сотрудника по его ID во внешней системе (ТЗ 5.9)."""
        ...

    async def employee_alerts(
        self, employee_id: UUID, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[EmployeeAlert]:
        """Страница от новых к старым; statuses — фильтр по статусу назначения."""
        ...

    async def employee_alert(self, employee_id: UUID, alert_id: UUID) -> EmployeeAlert | None:
        """Один алерт или None, если сотрудник — не получатель."""
        ...

    async def employee_counts(self, employee_id: UUID) -> EmployeeAlertCounts:
        """Счётчик по открытым алертам."""
        ...

    async def mark_opened(self, employee_id: UUID, alert_id: UUID) -> bool:
        """Запоминает первое открытие. False — сотрудник не получатель. На SLA не влияет."""
        ...
