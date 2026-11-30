"""HTTP-схема AlertDetails (contracts/openapi.yaml): алерт и его получатели.

Имя получателя отдаётся только в карточке GET /alerts/{id} (scope alerts:read); контакты не отдаются никогда.
"""

from dataclasses import asdict
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.domain.models.alert import Alert, AlertAssignment


class AssignmentBody(BaseModel):
    """Получатель алерта. employee_name — только при чтении со scope alerts:read (AGENTS 4, п. 23)."""

    id: UUID
    employee_id: UUID
    employee_name: str | None = None
    level: int
    required: bool
    status: str
    sla_deadline: UtcDateTime
    reacted_at: UtcDateTime | None
    reacted_via: str | None
    comment: str | None


class AlertDetailsBody(BaseModel):
    """Алерт с получателями."""

    id: UUID
    type_code: str
    severity: str
    status: str
    resolution: str | None
    late: bool
    tms_trip_id: str | None
    unit_id: str | None
    compartment: int | None
    sensor: str | None
    triggered_at: UtcDateTime
    resolved_at: UtcDateTime | None
    assignments: list[AssignmentBody]
    criteria_snapshot: dict[str, object]
    directory_revision: int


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
        unit_id=alert.unit_id,
        compartment=alert.compartment,
        sensor=alert.sensor,
        triggered_at=alert.triggered_at,
        resolved_at=alert.resolved_at,
        assignments=[_assignment(item, (names or {}).get(item.id)) for item in assignments],
        criteria_snapshot={key: value for key, value in asdict(snapshot).items() if value is not None},
        directory_revision=alert.directory_revision,
    )


def _assignment(assignment: AlertAssignment, employee_name: str | None) -> AssignmentBody:
    return AssignmentBody(
        id=assignment.id,
        employee_id=assignment.employee_id,
        employee_name=employee_name,
        level=assignment.level,
        required=assignment.required,
        status=assignment.status.value,
        sla_deadline=assignment.sla_deadline,
        reacted_at=assignment.reacted_at,
        reacted_via=assignment.reacted_via,
        comment=assignment.comment,
    )


class AcceptedBody(BaseModel):
    """Ответ 202 Accepted: действие поставлено в очередь."""

    status: Literal["accepted"]
