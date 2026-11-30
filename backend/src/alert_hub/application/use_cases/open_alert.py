"""Открыть новый алерт: строка alerts и первая запись журнала created в одной транзакции (ТЗ 4.6, 6.2)."""

from uuid import uuid4

import structlog

from alert_hub.application.ports.alerts import AlertJournalStore
from alert_hub.application.ports.clock import Clock
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert, create_alert
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert

logger = structlog.get_logger(__name__)


class OpenAlert:
    """Создаёт алерт в статусе created. Получателей и уведомления добавят этапы 3 и 4."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def execute(
        self, store: AlertJournalStore, new_alert: NewAlert, details: tuple[tuple[str, str], ...]
    ) -> Alert:
        """Сохраняет алерт и запись created; details — подробности срабатывания без персональных данных."""
        alert = create_alert(new_alert)
        await store.alerts.add(alert)
        entry = TimelineEntry(
            id=uuid4(),
            alert_id=alert.id,
            event=AlertEvent.CREATED.value,
            recorded_at=self._clock.now(),
            details=details,
        )
        await store.timeline.append(entry)
        logger.warning("alert_created", alert_id=str(alert.id), type_code=alert.type_code, unit_id=alert.unit_id,
                       dedup_key=alert.dedup_key, late=alert.late)  # fmt: skip
        return alert
