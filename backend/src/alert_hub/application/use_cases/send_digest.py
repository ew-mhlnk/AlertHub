"""Отправка сводки по задаче scheduled_jobs (scope = digest) и её повторы (AGENTS 4, п. 26; FR-51, FR-52).

Временный сбой — повтор всей сводки с тем же составом по графику пауз. Сводка дошла или попытки кончились —
каждый алерт сводки записывается в журнал доставки как отдельная попытка, а дальше работает обычная логика
FR-51: отметка notified, резервный канал или TECH-DELIVERY. Итог по всем алертам сводки — одна транзакция.

Пока сводка отправляется или ждёт повтора, её dedup_key занят, и новые отложенные алерты не могут поставить
свою сводку. Поэтому, завершая сводку, проверяем журнал: если кто-то ещё ждёт, ставим следующую сводку.
"""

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


class FinishDigest:
    """Итог сводки по всем её алертам и следующая сводка для тех, кто ждёт, — одной транзакцией."""

    def __init__(
        self, unit_of_work: NotificationUnitOfWorkFactory, parameters: NotificationParametersSource,
        record: RecordDelivery, clock: Clock,
    ) -> None:  # fmt: skip
        self._unit_of_work = unit_of_work
        self._parameters = parameters
        self._record = record
        self._clock = clock

    async def sent(self, job_id: UUID, task: DigestTask, prepared: PreparedDigest, result: DeliveryResult) -> None:
        """Сводка дошла или попытки кончились: падение процесса не оставит часть алертов без записи в журнале."""
        schedule = (await self._parameters.load()).retry
        async with self._unit_of_work() as store:
            for member in prepared.members:
                send_task = SendTask(member.assignment_id, task.channel, task.attempt)
                await self._record.record_in(store, DeliveryReport(job_id, send_task, member.target, result), schedule)
            await self._schedule_tail(store, task)
            await store.commit()

    async def nothing_to_send(self, job_id: UUID, task: DigestTask) -> None:
        """Все алерты сводки закрыты, но за время её повтора могли отложиться новые."""
        async with self._unit_of_work() as store:
            await store.jobs.complete(job_id)
            await self._schedule_tail(store, task)
            await store.commit()

    async def _schedule_tail(self, store: NotificationStore, task: DigestTask) -> None:
        # Задача этой сводки уже завершена в этой транзакции, поэтому dedup_key свободен.
        waiting = await store.deliveries.awaiting_digest(task.employee_id, task.channel)
        if waiting:
            await store.jobs.schedule(DigestTask(task.employee_id, task.channel).to_job(self._clock.now()))
            logger.info("digest_tail_scheduled", employee_id=str(task.employee_id), alerts=len(waiting))


class SendDigest:
    """Обработчик задачи сводки."""

    periodic = False

    def __init__(self, prepare: PrepareDigest, retry: RetryDigest, finish: FinishDigest) -> None:
        self._prepare = prepare
        self._retry = retry
        self._finish = finish

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает None: следующие шаги ставятся в транзакциях журнала доставки."""
        task = DigestTask.from_job(job)
        prepared = await self._prepare.execute(task)
        if prepared is None:
            await self._finish.nothing_to_send(job.id, task)
            return None
        result = await prepared.dispatch.deliver()
        logger.info("digest_attempt", employee_id=str(task.employee_id), alerts=len(prepared.members),
                    attempt=task.attempt, status=result.status.value, error=result.error)  # fmt: skip
        if not await self._retry.execute(job.id, task, prepared, result):
            await self._finish.sent(job.id, task, prepared, result)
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
