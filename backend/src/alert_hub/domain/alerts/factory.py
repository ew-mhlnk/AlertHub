"""Создание нового алерта: статус берётся из журнала с одним событием created (AGENTS 3, п. 7)."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import status_from_journal
from alert_hub.domain.models.alert import Alert, CriteriaSnapshot


@dataclass(frozen=True, slots=True)
class NewAlert:
    """Что известно о нарушении в момент срабатывания.

    triggered_at — время срабатывания по часам устройства (FR-12). late — нарушение уже в прошлом,
    данные пришли с опозданием (FR-13). directory_revision — ревизия справочника, по которой создан
    алерт (AGENTS 4, п. 22).
    """

    alert_type: AlertType
    dedup_key: str
    triggered_at: datetime
    directory_revision: int
    late: bool = False
    trip_id: UUID | None = None
    unit_id: str | None = None
    compartment: int | None = None
    sensor: str | None = None
    criteria_snapshot: CriteriaSnapshot = field(default_factory=CriteriaSnapshot)


def create_alert(new_alert: NewAlert) -> Alert:
    """Новый алерт в статусе created. Критичность — по умолчанию из справочника типа."""
    return Alert(
        id=uuid4(),
        type_code=new_alert.alert_type.code,
        dedup_key=new_alert.dedup_key,
        severity=new_alert.alert_type.default_severity,
        status=status_from_journal([AlertEvent.CREATED]),
        triggered_at=new_alert.triggered_at,
        directory_revision=new_alert.directory_revision,
        trip_id=new_alert.trip_id,
        unit_id=new_alert.unit_id,
        compartment=new_alert.compartment,
        sensor=new_alert.sensor,
        late=new_alert.late,
        criteria_snapshot=new_alert.criteria_snapshot,
    )
