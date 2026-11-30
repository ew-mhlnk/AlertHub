"""HTTP-схема AlertDetails (contracts/openapi.yaml): алерт и его получатели без персональных данных."""

from dataclasses import asdict
from uuid import UUID

from pydantic import BaseModel

from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.domain.models.alert import Alert, AlertAssignment


class AssignmentBody(BaseModel):
    """Получатель алерта. ФИО не отдаём: для этого нужен scope alerts:read (этап 7)."""

    id: UUID
    employee_id: UUID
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


def alert_details(alert: Alert, assignments: list[AlertAssignment]) -> AlertDetailsBody:
    """Ответ AlertDetails из доменных объектов."""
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
        assignments=[_assignment(item) for item in assignments],
        criteria_snapshot={key: value for key, value in asdict(snapshot).items() if value is not None},
        directory_revision=alert.directory_revision,
    )


def _assignment(assignment: AlertAssignment) -> AssignmentBody:
    return AssignmentBody(
        id=assignment.id,
        employee_id=assignment.employee_id,
        level=assignment.level,
        required=assignment.required,
        status=assignment.status.value,
        sla_deadline=assignment.sla_deadline,
        reacted_at=assignment.reacted_at,
        reacted_via=assignment.reacted_via,
        comment=assignment.comment,
    )
