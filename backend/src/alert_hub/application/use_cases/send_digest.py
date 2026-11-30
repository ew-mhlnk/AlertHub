"""Отправка сводки по задаче scheduled_jobs (scope = digest) и её повторы (AGENTS 4, п. 26; FR-51, FR-52).

Временный сбой — повтор всей сводки с тем же составом по графику пауз. Сводка дошла или попытки кончились —
каждый алерт сводки записывается в журнал доставки как отдельная попытка, а дальше работает обычная логика
FR-51: отметка notified, резервный канал или TECH-DELIVERY.
"""

from datetime import datetime
from uuid import UUID

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notification_channel import DeliveryResult
from alert_hub.application.ports.notifications import (
    DeliveryRecord,
    NotificationParametersSource,
    NotificationUnitOfWorkFactory,
)
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.use_cases.notification_jobs import DigestTask, SendTask
from alert_hub.application.use_cases.prepare_digest import PreparedDigest, PrepareDigest
from alert_hub.application.use_cases.record_delivery import DeliveryReport, RecordDelivery
from alert_hub.domain.notifications.delivery import DeliveryStatus

logger = structlog.get_logger(__name__)


class RetryDigest:
    """Повтор сводки после временного сбоя: строки журнала по каждому алерту и новая задача — одной транзакцией."""

    def __init__(
        self, unit_of_work: NotificationUnitOfWorkFactory, parameters: NotificationParametersSource, clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._parameters = parameters
        self._clock = clock

    async def execute(self, job_id: UUID, task: DigestTask, prepared: PreparedDigest, result: DeliveryResult) -> bool:
        """True — повтор поставлен; False — сбой не временный или попытки кончились."""
        schedule = (await self._parameters.load()).retry
        if result.status is not DeliveryStatus.TEMPORARY_FAILURE or task.attempt >= schedule.max_attempts:
            return False
        async with self._unit_of_work() as store:
            now = self._clock.now()
            for member in prepared.members:
                await store.deliveries.append(_failed(member.assignment_id, task, result, member.target.address_masked))
            await store.jobs.complete(job_id)
            retry = DigestTask(task.employee_id, task.channel, task.attempt + 1, prepared.assignment_ids)
            await store.jobs.schedule(retry.to_job(now + schedule.delays[task.attempt - 1]))
            await store.commit()
        return True


class SendDigest:
    """Обработчик задачи сводки."""

    periodic = False

    def __init__(self, prepare: PrepareDigest, record: RecordDelivery, retry: RetryDigest) -> None:
        self._prepare = prepare
        self._record = record
        self._retry = retry

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает None: следующие шаги ставятся в транзакциях журнала доставки."""
        task = DigestTask.from_job(job)
        prepared = await self._prepare.execute(task)
        if prepared is None:
            return None
        result = await prepared.dispatch.deliver()
        logger.info("digest_attempt", employee_id=str(task.employee_id), alerts=len(prepared.members),
                    attempt=task.attempt, status=result.status.value, error=result.error)  # fmt: skip
        if await self._retry.execute(job.id, task, prepared, result):
            return None
        for member in prepared.members:
            send_task = SendTask(member.assignment_id, task.channel, task.attempt)
            await self._record.execute(DeliveryReport(job.id, send_task, member.target, result))
        return None


def _failed(
    assignment_id: UUID, task: DigestTask, result: DeliveryResult, address_masked: str | None
) -> DeliveryRecord:
    sent_at: datetime | None = None
    return DeliveryRecord(
        assignment_id=assignment_id,
        channel=task.channel,
        attempt=task.attempt,
        status=result.status,
        address_masked=address_masked,
        error=result.error,
        sent_at=sent_at,
    )
