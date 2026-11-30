"""Открыть новый алерт: строка alerts, запись created, получатели и задачи отправки — в одной транзакции.

ТЗ 4.6, 6.2, FR-30; AGENTS 3, п. 10. Если получателей нет, открывается TECH-DELIVERY администратору
(AGENTS 4, п. 11): алерт не должен «зависнуть» без ответственного.
"""

from uuid import uuid4

import structlog

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues, render_dedup_key
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert, create_alert
from alert_hub.domain.alerts.late_policy import closes_on_creation
from alert_hub.domain.alerts.technical_types import TECH_DELIVERY
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert

logger = structlog.get_logger(__name__)


class OpenAlert:
    """Создаёт алерт в статусе created и назначает получателей первого уровня (FR-30, FR-41)."""

    def __init__(self, clock: Clock, recipients: AssignRecipients, journal: RecordAlertEvent) -> None:
        self._clock = clock
        self._recipients = recipients
        self._journal = journal

    async def execute(self, store: AlertsStore, new_alert: NewAlert, details: tuple[tuple[str, str], ...]) -> Alert:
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
        # Опоздавший алерт с политикой auto_resolve_with_report сразу закрывается: срочно поднимать людей
        # незачем, а тихое письмо при закрытии (FR-44) отправляет этап 4.
        if not closes_on_creation(new_alert.alert_type, new_alert.late):
            assigned = await self._recipients.execute(store, alert, new_alert.alert_type)
            if assigned == 0 and alert.type_code != TECH_DELIVERY:
                await self._report_unassigned(store, alert)
        return alert

    async def _report_unassigned(self, store: AlertsStore, alert: Alert) -> None:
        # TECH-DELIVERY сам себе не создаётся (иначе бесконечная цепочка, если пуста и роль admin).
        alert_type = (await store.alert_types.load_active()).get(TECH_DELIVERY)
        if alert_type is None:
            logger.error("alert_without_recipients", alert_id=str(alert.id), type_code=alert.type_code)
            return
        dedup_key = render_dedup_key(
            alert_type.dedup_template, DedupValues(TECH_DELIVERY, origin_type_code=alert.type_code)
        )
        details = (("alert_id", str(alert.id)), ("origin_type_code", alert.type_code), ("reason", "no_recipients"))
        now = self._clock.now()
        open_alert = await store.alerts.find_open_by_dedup_key(dedup_key)
        if open_alert is not None:
            await self._journal.execute(store, AlertChange(open_alert, AlertEvent.VIOLATION_REPEATED, now, details))
            return
        revision = await store.alert_types.revision()
        await self.execute(store, NewAlert(alert_type, dedup_key, now, revision), details)
