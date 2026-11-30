"""Порт чтения алертов для API: списки с фильтрами, карточка, журнал, «мои алерты» (ТЗ 7.1).

Чтение отдельно от репозиториев записи: здесь нет блокировок и транзакций изменения, только выборки.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class AlertFilter:
    """Фильтры GET /alerts. Пустое значение — фильтра нет. Период — по triggered_at, конец не включается."""

    statuses: frozenset[AlertStatus] = frozenset()
    type_code: str | None = None
    tms_trip_id: str | None = None
    unit_id: str | None = None
    late: bool | None = None
    triggered_from: datetime | None = None
    triggered_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class RecipientView:
    """Получатель алерта и его имя (имя — только для чтения со scope alerts:read; псевдонимизированный — None)."""

    assignment: AlertAssignment
    employee_name: str | None


@dataclass(frozen=True, slots=True)
class AlertView:
    """Карточка алерта: сам алерт и получатели."""

    alert: Alert
    recipients: Sequence[RecipientView] = field(default_factory=tuple)


class AlertQueries(Protocol):
    """Выборки алертов. Сортировка списков — от новых к старым, журнала — по времени записи."""

    async def list_alerts(self, alert_filter: AlertFilter, page: PageRequest) -> Page[Alert]:
        """Страница алертов по фильтру."""
        ...

    async def get_view(self, alert_id: UUID) -> AlertView | None:
        """Карточка алерта или None."""
        ...

    async def timeline(self, alert_id: UUID, page: PageRequest) -> Page[TimelineEntry]:
        """Страница журнала алерта (пустая, если алерта нет — существование проверяет сценарий)."""
        ...

    async def employee_alerts(
        self, employee_id: UUID, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[Alert]:
        """Алерты, где сотрудник — получатель; statuses — фильтр по статусу его назначения."""
        ...

    async def find_employee(self, system: IdentitySystem, external_id: str) -> UUID | None:
        """id сотрудника по его ID во внешней системе (ТЗ 5.9)."""
        ...
