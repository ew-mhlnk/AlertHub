"""Порт чтения алертов для API: списки с фильтрами, карточка, журнал, доказательства (ТЗ 7.1).

Чтение отдельно от репозиториев записи: здесь нет блокировок и транзакций изменения, только выборки.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.response_deadline import ResponseDeadline
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import AlertCategory, GeofenceKind, Severity
from alert_hub.domain.models.trip import GeoPoint
from alert_hub.domain.notifications.recipient_rule import RecipientRule


class AlertSort(StrEnum):
    """Поля, по которым сортируется GET /alerts. title — название типа, status — по ходу работы с алертом."""

    TRIGGERED_AT = "triggered_at"
    TITLE = "title"
    SEVERITY = "severity"
    STATUS = "status"
    TMS_TRIP_ID = "tms_trip_id"
    TMS_ORDER_ID = "tms_order_id"
    UNIT_ID = "unit_id"


@dataclass(frozen=True, slots=True)
class AlertFilter:
    """Фильтры GET /alerts. Пустое значение — фильтра нет. Период — по triggered_at, конец не включается."""

    statuses: frozenset[AlertStatus] = frozenset()
    categories: frozenset[AlertCategory] = frozenset()
    severity: Severity | None = None
    type_code: str | None = None
    tms_trip_id: str | None = None
    tms_order_id: str | None = None
    unit_id: str | None = None
    late: bool | None = None
    triggered_from: datetime | None = None
    triggered_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class AlertListItem:
    """Строка списка: алерт, группа его типа и срок ответа, который идёт сейчас (None — ждать некого)."""

    alert: Alert
    category: AlertCategory
    deadline: ResponseDeadline | None
    title: str
    """Название типа из справочника: что случилось."""
    manager_name: str | None = None
    """Менеджер среди получателей: по нему консоль собирает просьбы заполнить заказ."""


@dataclass(frozen=True, slots=True)
class RecipientView:
    """Получатель алерта и его имя (имя — только для чтения со scope alerts:read; псевдонимизированный — None)."""

    assignment: AlertAssignment
    employee_name: str | None


@dataclass(frozen=True, slots=True)
class AlertView:
    """Карточка алерта: строка списка, получатели и уровни матрицы, до которых эскалация ещё не дошла."""

    item: AlertListItem
    recipients: Sequence[RecipientView] = field(default_factory=tuple)
    next_levels: Sequence[RecipientRule] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class EvidencePoint:
    """Числовое показание, °C."""

    recorded_at: datetime
    sensor: str
    value: float


@dataclass(frozen=True, slots=True)
class SitePoint:
    """Центр точки погрузки или выгрузки задания."""

    kind: GeofenceKind
    center: GeoPoint


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    """Доказательства алерта из хранилища.

    points — ряд, прореженный без потери пиков; points_total — сколько показаний было до прореживания.
    setpoint_tolerance — допуск по умолчанию из справочника: он нужен, если в заказе допуска нет (FR-1a).
    """

    alert: Alert
    points: Sequence[EvidencePoint]
    points_total: int
    position: GeoPoint | None
    sites: Sequence[SitePoint]
    setpoint_tolerance: int


class AlertQueries(Protocol):
    """Выборки алертов. Списки без page.order — от новых к старым, журнал — по времени записи."""

    async def list_alerts(self, alert_filter: AlertFilter, page: PageRequest) -> Page[AlertListItem]:
        """Страница алертов по фильтру."""
        ...

    async def get_view(self, alert_id: UUID) -> AlertView | None:
        """Карточка алерта или None."""
        ...

    async def evidence(self, alert_id: UUID) -> EvidenceRecord | None:
        """Показания, на которых сработал алерт, и место срабатывания или None, если алерта нет."""
        ...

    async def timeline(self, alert_id: UUID, page: PageRequest) -> Page[TimelineEntry]:
        """Страница журнала алерта (пустая, если алерта нет — существование проверяет сценарий)."""
        ...
