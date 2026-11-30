"""Записать событие алерта: журнал + пересчёт статуса по журналу (ТЗ 4.6, 6.2; AGENTS 3, п. 7)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

import structlog

from alert_hub.application.ports.alerts import AlertJournalStore
from alert_hub.application.ports.clock import Clock
from alert_hub.domain.alerts.events import INFORMATIONAL_EVENTS, AlertEvent
from alert_hub.domain.alerts.lifecycle import apply_event
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class AlertChange:
    """Событие для алерта. occurred_at — когда оно случилось по смыслу (для авто-закрытия — время устройства)."""

    alert: Alert
    event: AlertEvent
    occurred_at: datetime
    details: tuple[tuple[str, str], ...] = ()


class RecordAlertEvent:
    """Пишет событие в журнал и, если событие меняет статус, сохраняет новый статус алерта."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def execute(self, store: AlertJournalStore, change: AlertChange) -> Alert:
        """Возвращает алерт после события. Недопустимый переход — InvalidAlertTransitionError."""
        alert = change.alert
        updated = apply_event(alert, change.event, change.occurred_at)
        if change.event not in INFORMATIONAL_EVENTS:
            updated = await store.alerts.save(updated)
        entry = TimelineEntry(
            id=uuid4(),
            alert_id=alert.id,
            event=change.event.value,
            recorded_at=self._clock.now(),
            details=change.details,
        )
        await store.timeline.append(entry)
        logger.info("alert_event_recorded", alert_id=str(alert.id), alert_event=change.event.value,
                    status=updated.status.value)  # fmt: skip
        return updated
