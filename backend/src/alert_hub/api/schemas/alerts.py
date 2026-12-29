"""HTTP-схема AlertDetails (contracts/openapi.yaml): алерт и его получатели.

Имя получателя отдаётся только в карточке GET /alerts/{id} (scope alerts:read); контакты не отдаются никогда.
"""

from dataclasses import asdict
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from alert_hub.api.schemas.response_deadline import ResponseDeadlineBody, response_deadline
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.alert_queries import AlertView
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.notifications.recipient_rule import RecipientRule


class AssignmentBody(BaseModel):
    """Получатель алерта. employee_name — только при чтении со scope alerts:read (AGENTS 4, п. 23)."""

    id: UUID
    employee_id: UUID
    employee_name: str | None = None
    level: int
    role: str | None = None
    required: bool
    status: str
    sla_deadline: UtcDateTime
    sla_sec: int
    reacted_at: UtcDateTime | None
    reacted_via: str | None
    comment: str | None


class NextLevelBody(BaseModel):
    """Уровень матрицы, до которого эскалация ещё не дошла (FR-41)."""

    level: int
    role: str
    sla_sec: int


class AlertDetailsBody(BaseModel):
    """Алерт с получателями."""

    id: UUID
    type_code: str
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
    assignments: list[AssignmentBody]
    criteria_snapshot: dict[str, object]
    directory_revision: int
    title: str | None = None
    category: str | None = None
    response_deadline: ResponseDeadlineBody | None = None
    next_levels: list[NextLevelBody] = []


def alert_card(view: AlertView) -> AlertDetailsBody:
    """Ответ GET /alerts/{id}: AlertDetails с именами получателей, сроком ответа и следующими уровнями."""
    names = {item.assignment.id: item.employee_name for item in view.recipients}
    details = alert_details(view.item.alert, [item.assignment for item in view.recipients], names)
    extra = {
        "title": view.item.title,
        "category": view.item.category.value,
        "response_deadline": response_deadline(view.item.deadline),
        "next_levels": [_next_level(rule) for rule in view.next_levels],
    }
    return details.model_copy(update=extra)


def _next_level(rule: RecipientRule) -> NextLevelBody:
    return NextLevelBody(level=rule.level, role=rule.role.value, sla_sec=rule.sla_sec)


def alert_details(
    alert: Alert, assignments: list[AlertAssignment], names: dict[UUID, str | None] | None = None
) -> AlertDetailsBody:
    """Ответ AlertDetails из доменных объектов. names — имена получателей по id назначения (None — не отдавать)."""
    snapshot = alert.criteria_snapshot
    return AlertDetailsBody(
        id=alert.id,
        type_code=alert.type_code,
        severity=alert.severity.value,
        status=alert.status.value,
        resolution=None if alert.resolution is None else alert.resolution.value,
        late=alert.late,
        tms_trip_id=snapshot.tms_trip_id,
        tms_order_id=snapshot.tms_order_id,
        unit_id=alert.unit_id,
        compartment=alert.compartment,
        sensor=alert.sensor,
        triggered_at=alert.triggered_at,
        resolved_at=alert.resolved_at,
        assignments=[_assignment(item, (names or {}).get(item.id)) for item in assignments],
        criteria_snapshot=criteria_body(alert),
        directory_revision=alert.directory_revision,
    )


def criteria_body(alert: Alert) -> dict[str, object]:
    """Критерии рейса на момент срабатывания без пустых полей."""
    return {key: value for key, value in asdict(alert.criteria_snapshot).items() if value is not None}


def _assignment(assignment: AlertAssignment, employee_name: str | None) -> AssignmentBody:
    return AssignmentBody(
        id=assignment.id,
        employee_id=assignment.employee_id,
        employee_name=employee_name,
        level=assignment.level,
        role=None if assignment.role is None else assignment.role.value,
        required=assignment.required,
        status=assignment.status.value,
        sla_deadline=assignment.sla_deadline,
        sla_sec=assignment.sla_sec,
        reacted_at=assignment.reacted_at,
        reacted_via=assignment.reacted_via,
        comment=assignment.comment,
    )


class AcceptedBody(BaseModel):
    """Ответ 202 Accepted: действие поставлено в очередь."""

    status: Literal["accepted"]
