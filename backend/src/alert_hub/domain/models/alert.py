"""Алерт и назначение получателя (ТЗ 6.1; AGENTS 4, пп. 1, 2, 5, 22)."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, Resolution
from alert_hub.domain.models.enums import Channel, RecipientRole, Severity


@dataclass(frozen=True, slots=True)
class CriteriaSnapshot:
    """Критерии рейса на момент срабатывания: чтобы разбор алерта не зависел от поздних правок в TMS.

    tms_leg_id и tms_order_id — задание и заказ: по ним order.cancelled находит алерты отменённого задания.
    """

    tms_trip_id: str | None = None
    tms_leg_id: str | None = None
    tms_order_id: str | None = None
    temp_min: int | None = None
    temp_max: int | None = None
    setpoint: int | None = None
    setpoint_tolerance: int | None = None
    reefer_mode: str | None = None


@dataclass(slots=True)
class Alert:
    """Зафиксированное нарушение. unit_id и trip_id пустые у системных алертов (FR-7, TECH-*)."""

    id: UUID
    type_code: str
    dedup_key: str
    severity: Severity
    status: AlertStatus
    triggered_at: datetime
    directory_revision: int
    trip_id: UUID | None = None
    unit_id: str | None = None
    compartment: int | None = None
    sensor: str | None = None
    late: bool = False
    resolution: Resolution | None = None
    resolved_at: datetime | None = None
    criteria_snapshot: CriteriaSnapshot = field(default_factory=CriteriaSnapshot)
    version: int = 0


@dataclass(slots=True)
class AlertAssignment:
    """Получатель алерта со своей реакцией и своим SLA (FR-31, FR-40).

    role, sla_sec, channels, fallback_channel — снимок строки матрицы получателей на момент назначения:
    правка справочника не меняет уже созданные назначения (AGENTS 4, п. 22).
    escalated_at — когда по этому получателю подключили следующий уровень (FR-40, FR-43). Пока пусто,
    эскалация возможна; после — нет: повторный запуск таймера или вторая реплика не добавят уровень дважды (NFR-4).
    """

    id: UUID
    alert_id: UUID
    employee_id: UUID
    level: int
    required: bool
    status: AssignmentStatus
    sla_deadline: datetime
    reacted_at: datetime | None = None
    reacted_via: str | None = None
    comment: str | None = None
    reassigned_from_id: UUID | None = None
    version: int = 0
    role: RecipientRole | None = None
    sla_sec: int = 0
    channels: tuple[Channel, ...] = ()
    fallback_channel: Channel | None = None
    escalated_at: datetime | None = None
