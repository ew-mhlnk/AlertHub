"""HTTP-схемы личного кабинета: EmployeeAlert*, MyAssignment (contracts/openapi.yaml; D-19)."""

from pydantic import BaseModel

from alert_hub.api.pagination import encode_cursor
from alert_hub.api.schemas.alert_pages import AlertSummaryBody, alert_summary
from alert_hub.api.schemas.alerts import criteria_body
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.employee_alerts import EmployeeAlert, EmployeeAlertCounts
from alert_hub.application.ports.pages import Page
from alert_hub.domain.alerts.assignment_lifecycle import allowed_reactions
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES


class MyAssignmentBody(BaseModel):
    """Моя часть алерта: статус, срок и кнопки."""

    status: str
    sla_deadline: UtcDateTime
    sla_sec: int
    overdue: bool
    reactions: list[str]
    opened_at: UtcDateTime | None


class EmployeeAlertBody(AlertSummaryBody):
    """Строка «моих алертов»."""

    mine: MyAssignmentBody


class EmployeeAlertDetailsBody(EmployeeAlertBody):
    """Карточка своего алерта. Других получателей и их ответов здесь нет."""

    criteria_snapshot: dict[str, object]


class EmployeeAlertPageBody(BaseModel):
    """Страница «моих алертов»."""

    items: list[EmployeeAlertBody]
    next_cursor: str | None


class EmployeeAlertSummaryBody(BaseModel):
    """Счётчик."""

    open: int
    waiting: int
    overdue: int


def employee_alert_page(page: Page[EmployeeAlert]) -> EmployeeAlertPageBody:
    """Ответ EmployeeAlertPage."""
    items = [EmployeeAlertBody(**dict(alert_summary(entry.item)), mine=_mine(entry)) for entry in page.items]
    return EmployeeAlertPageBody(items=items, next_cursor=encode_cursor(page.next_cursor))


def employee_alert_details(entry: EmployeeAlert) -> EmployeeAlertDetailsBody:
    """Ответ EmployeeAlertDetails."""
    return EmployeeAlertDetailsBody(
        **dict(alert_summary(entry.item)), mine=_mine(entry), criteria_snapshot=criteria_body(entry.item.alert)
    )


def employee_alert_counts(counts: EmployeeAlertCounts) -> EmployeeAlertSummaryBody:
    """Ответ EmployeeAlertSummary."""
    return EmployeeAlertSummaryBody(open=counts.open, waiting=counts.waiting, overdue=counts.overdue)


def _mine(entry: EmployeeAlert) -> MyAssignmentBody:
    assignment = entry.assignment
    closed = entry.item.alert.status in CLOSED_ALERT_STATUSES
    return MyAssignmentBody(
        status=assignment.status.value,
        sla_deadline=assignment.sla_deadline,
        sla_sec=assignment.sla_sec,
        overdue=entry.overdue,
        reactions=[] if closed else [reaction.value for reaction in allowed_reactions(assignment.status)],
        opened_at=entry.opened_at,
    )
