"""Записать итог попытки отправки и поставить следующий шаг одной транзакцией (FR-51, FR-52; AGENTS 4, п. 26).

Журнал deliveries, отметка notified у алерта, повтор или резервный канал и TECH-DELIVERY коммитятся вместе:
после сбоя процесса ни попытка, ни следующий шаг не теряются (AGENTS 3, п. 10).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notification_channel import DeliveryResult
from alert_hub.application.ports.notifications import (
    DeliveryRecord,
    NotificationParametersSource,
    NotificationStore,
    NotificationUnitOfWorkFactory,
)
from alert_hub.application.use_cases.notification_jobs import SendTask
from alert_hub.application.use_cases.notification_target import DeliveryTarget
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.alerts.technical_types import TECH_DELIVERY
from alert_hub.domain.notifications.delivery import (
    DeliveryAttempt,
    DeliveryDecision,
    DeliveryStatus,
    NextStep,
    RetrySchedule,
    decide_next_step,
)
from alert_hub.domain.notifications.template import TemplatePurpose

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DeliveryReport:
    """Итог попытки: задача, что отправляли, кому и что ответил канал."""

    job_id: UUID
    task: SendTask
    recipient: DeliveryTarget
    result: DeliveryResult


@dataclass(frozen=True, slots=True)
class DeliveryRecorders:
    """Как записывать последствия: события алерта и технические алерты."""

    journal: RecordAlertEvent
    technical_alerts: RaiseTechnicalAlert


class RecordDelivery:
    """Пишет попытку в журнал доставки и ставит следующий шаг (FR-51)."""

    def __init__(
        self,
        unit_of_work: NotificationUnitOfWorkFactory,
        parameters: NotificationParametersSource,
        recorders: DeliveryRecorders,
        clock: Clock,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._parameters = parameters
        self._recorders = recorders
        self._clock = clock

    async def execute(self, report: DeliveryReport) -> DeliveryDecision:
        """Возвращает принятое решение (done / retry / fallback / give_up / exhausted)."""
        schedule = (await self._parameters.load()).retry
        async with self._unit_of_work() as store:
            decision = await self.record_in(store, report, schedule)
            await store.commit()
        return decision

    async def record_in(
        self, store: NotificationStore, report: DeliveryReport, schedule: RetrySchedule
    ) -> DeliveryDecision:
        """То же внутри чужой транзакции: сводка записывает итог всех своих алертов одним коммитом."""
        now = self._clock.now()
        await store.deliveries.append(_record(report, now))
        if report.result.status is DeliveryStatus.DELIVERED:
            await self._mark_notified(store, report.recipient.alert_id, now)
        delivered = await store.deliveries.has_delivered(
            report.task.assignment_id, count_cabinet=not report.recipient.urgent
        )
        decision = decide_next_step(_attempt(report), report.result.status, schedule, delivered)
        # Задачу завершаем здесь же: следующая попытка того же канала использует тот же dedup_key.
        await store.jobs.complete(report.job_id)
        await self._follow_up(store, report, decision, now)
        logger.info("notification_next_step", step=decision.step.value, attempt=report.task.attempt)
        return decision

    async def _mark_notified(self, store: NotificationStore, alert_id: UUID, now: datetime) -> None:
        # Первая успешная доставка переводит алерт created → notified (диаграмма 4.6).
        alert = await store.alerts.lock(alert_id)
        if alert is not None and can_apply(alert.status, AlertEvent.NOTIFIED):
            await self._recorders.journal.execute(store, AlertChange(alert, AlertEvent.NOTIFIED, now))

    async def _follow_up(
        self, store: NotificationStore, report: DeliveryReport, decision: DeliveryDecision, now: datetime
    ) -> None:
        task = report.task
        if decision.step is NextStep.RETRY and decision.delay is not None:
            retry = SendTask(task.assignment_id, task.channel, task.attempt + 1, task.is_fallback, task.purpose)
            await store.jobs.schedule(retry.to_job(now + decision.delay))
        elif decision.step is NextStep.FALLBACK and decision.channel is not None:
            fallback = SendTask(task.assignment_id, decision.channel, is_fallback=True)
            await store.jobs.schedule(fallback.to_job(now))
        elif decision.step is NextStep.EXHAUSTED and task.purpose is TemplatePurpose.ALERT:
            await self._report_exhausted(store, report, now)
        elif decision.step is NextStep.EXHAUSTED:
            # Тихое письмо о закрытом алерте (FR-44) не повод поднимать TECH-DELIVERY: срочности нет, а попытка
            # и ошибка уже в журнале доставки (FR-52).
            logger.warning("silent_resolve_mail_not_delivered", alert_id=str(report.recipient.alert_id))

    async def _report_exhausted(self, store: NotificationStore, report: DeliveryReport, now: datetime) -> None:
        # Сбой всех каналов не останавливает SLA-эскалацию: молчание — тоже повод эскалировать (AGENTS 4, п. 26).
        recipient = report.recipient
        details = (
            ("assignment_id", str(report.task.assignment_id)),
            ("channel", report.task.channel.value),
            ("error", report.result.error or ""),
        )
        alert = await store.alerts.lock(recipient.alert_id)
        if alert is not None and can_apply(alert.status, AlertEvent.DELIVERY_FAILED):
            await self._recorders.journal.execute(store, AlertChange(alert, AlertEvent.DELIVERY_FAILED, now, details))
        values = DedupValues(TECH_DELIVERY, employee_id=str(recipient.employee_id))
        issue = TechnicalIssue(values, (("alert_id", str(recipient.alert_id)), *details))
        await self._recorders.technical_alerts.execute(store, issue)
        logger.error("notification_channels_exhausted", alert_id=str(recipient.alert_id))


def _attempt(report: DeliveryReport) -> DeliveryAttempt:
    task = report.task
    return DeliveryAttempt(task.channel, task.attempt, task.is_fallback, report.recipient.fallback_channel)


def _record(report: DeliveryReport, now: datetime) -> DeliveryRecord:
    delivered = report.result.status is DeliveryStatus.DELIVERED
    return DeliveryRecord(
        assignment_id=report.task.assignment_id,
        channel=report.task.channel,
        attempt=report.task.attempt,
        status=report.result.status,
        address_masked=report.recipient.address_masked,
        error=report.result.error,
        sent_at=now if delivered else None,
        is_fallback=report.task.is_fallback,
    )
