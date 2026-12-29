"""Параметры запросов списков: GET /alerts и GET /employees/{id}/alerts (contracts/openapi.yaml).

Параметры собраны в модели, чтобы не перечислять десяток аргументов в обработчике. Статусы приходят через
запятую (style: form, explode: false): ?status=created,notified.
Так же передаются группы типов: ?category=cargo,link. Неизвестное значение — 400.
"""

from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from alert_hub.api.pagination import DEFAULT_LIMIT, MAX_LIMIT, page_request
from alert_hub.application.ports.alert_queries import AlertFilter, AlertSort
from alert_hub.application.ports.pages import PageRequest, SortOrder
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus
from alert_hub.domain.models.enums import AlertCategory, IdentitySystem, Severity

ShortText = Annotated[str | None, Field(default=None, min_length=1, max_length=128)]


class PageQuery(BaseModel):
    """cursor — next_cursor предыдущей страницы; limit — от 1 до 200."""

    cursor: str | None = Field(default=None, max_length=512)
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)

    def page(self) -> PageRequest:
        """Запрос страницы; битый курсор — InvalidCursorError (400)."""
        return page_request(self.cursor, self.limit)


class SortDirection(StrEnum):
    """Направление сортировки."""

    ASC = "asc"
    DESC = "desc"


class SortedPageQuery(PageQuery):
    """Страница с сортировкой: sort — поле (список полей у каждого ресурса свой), без него — от новых к старым."""

    sort: StrEnum | None = None
    order: SortDirection = SortDirection.ASC

    def page(self) -> PageRequest:
        """Запрос страницы; курсор другой сортировки — InvalidCursorError (400)."""
        order = None if self.sort is None else SortOrder(self.sort.value, self.order is SortDirection.DESC)
        return page_request(self.cursor, self.limit, order)


class AlertListQuery(SortedPageQuery):
    """Фильтры и сортировка GET /alerts."""

    sort: AlertSort | None = None
    status: str | None = Field(default=None, max_length=256)
    category: str | None = Field(default=None, max_length=256)
    severity: Severity | None = None
    type_code: ShortText = None
    tms_trip_id: ShortText = None
    tms_order_id: ShortText = None
    unit_id: ShortText = None
    late: bool | None = None
    triggered_from: AwareDatetime | None = None
    triggered_to: AwareDatetime | None = None

    @field_validator("status")
    @classmethod
    def _known_statuses(cls, raw: str | None) -> str | None:
        _split(raw, AlertStatus)
        return raw

    @field_validator("category")
    @classmethod
    def _known_categories(cls, raw: str | None) -> str | None:
        _split(raw, AlertCategory)
        return raw

    def to_filter(self) -> AlertFilter:
        """Фильтр для сценария."""
        return AlertFilter(
            statuses=frozenset(AlertStatus(item) for item in _split(self.status, AlertStatus)),
            categories=frozenset(AlertCategory(item) for item in _split(self.category, AlertCategory)),
            severity=self.severity,
            type_code=self.type_code,
            tms_trip_id=self.tms_trip_id,
            tms_order_id=self.tms_order_id,
            unit_id=self.unit_id,
            late=self.late,
            triggered_from=self.triggered_from,
            triggered_to=self.triggered_to,
        )


class EmployeeSystemQuery(BaseModel):
    """В какой системе искать ID сотрудника."""

    system: IdentitySystem


class EmployeeAlertsQuery(PageQuery):
    """Параметры GET /employees/{id}/alerts: система сотрудника и фильтр статусов его назначения."""

    system: IdentitySystem
    status: str | None = Field(default=None, max_length=256)

    @field_validator("status")
    @classmethod
    def _known_statuses(cls, raw: str | None) -> str | None:
        _split(raw, AssignmentStatus)
        return raw

    def statuses(self) -> frozenset[AssignmentStatus]:
        """Статусы назначения из параметра status."""
        return frozenset(AssignmentStatus(item) for item in _split(self.status, AssignmentStatus))


def _split(raw: str | None, known: type[StrEnum]) -> list[str]:
    if raw is None or not raw.strip():
        return []
    items = [item.strip() for item in raw.split(",")]
    allowed = {member.value for member in known}
    unknown = [item for item in items if item not in allowed]
    if unknown:
        raise ValueError(f"Неизвестные значения: {', '.join(unknown)}")
    return items
