"""HTTP-схемы списков: AlertPage, AlertSummary, TimelinePage, TimelineEntry (contracts/openapi.yaml)."""

from uuid import UUID

from pydantic import BaseModel

from alert_hub.api.pagination import encode_cursor
from alert_hub.api.schemas.response_deadline import ResponseDeadlineBody, response_deadline
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.alert_queries import AlertListItem
from alert_hub.application.ports.pages import Page
from alert_hub.domain.journal.timeline import TimelineEntry


class AlertSummaryBody(BaseModel):
    """Строка списка алертов."""

    id: UUID
    type_code: str
    title: str
    category: str
    severity: str
    status: str
    resolution: str | None
    late: bool
    tms_trip_id: str | None
    tms_order_id: str | None
    unit_id: str | None
    compartment: int | None
    sensor: str | None
    triggered_at: UtcDateTime
    resolved_at: UtcDateTime | None
    response_deadline: ResponseDeadlineBody | None


class AlertRowBody(AlertSummaryBody):
    """Строка GET /alerts. Имени менеджера нет в списке сотрудника: в кабинете видна только своя часть (D-19)."""

    manager_name: str | None


class AlertPageBody(BaseModel):
    """Страница алертов."""

    items: list[AlertRowBody]
    next_cursor: str | None


class TimelineEntryBody(BaseModel):
    """Запись журнала алерта."""

    id: UUID
    event: str
    recorded_at: UtcDateTime
    actor_type: str | None
    actor_id: str | None
    payload: dict[str, str]


class TimelinePageBody(BaseModel):
    """Страница журнала."""

    items: list[TimelineEntryBody]
    next_cursor: str | None


def alert_page(page: Page[AlertListItem]) -> AlertPageBody:
    """Ответ AlertPage."""
    return AlertPageBody(
        items=[AlertRowBody(**dict(alert_summary(item)), manager_name=item.manager_name) for item in page.items],
        next_cursor=encode_cursor(page.next_cursor),
    )


def alert_summary(item: AlertListItem) -> AlertSummaryBody:
    """Строка AlertSummary."""
    alert = item.alert
    return AlertSummaryBody(
        id=alert.id,
        type_code=alert.type_code,
        title=item.title,
        category=item.category.value,
        severity=alert.severity.value,
        status=alert.status.value,
        resolution=None if alert.resolution is None else alert.resolution.value,
        late=alert.late,
        tms_trip_id=alert.criteria_snapshot.tms_trip_id,
        tms_order_id=alert.criteria_snapshot.tms_order_id,
        unit_id=alert.unit_id,
        compartment=alert.compartment,
        sensor=alert.sensor,
        triggered_at=alert.triggered_at,
        resolved_at=alert.resolved_at,
        response_deadline=response_deadline(item.deadline),
    )


def timeline_page(page: Page[TimelineEntry]) -> TimelinePageBody:
    """Ответ TimelinePage."""
    items = [
        TimelineEntryBody(
            id=entry.id,
            event=entry.event,
            recorded_at=entry.recorded_at,
            actor_type=entry.actor_type.value,
            actor_id=entry.actor_id,
            payload=dict(entry.details),
        )
        for entry in page.items
    ]
    return TimelinePageBody(items=items, next_cursor=encode_cursor(page.next_cursor))
