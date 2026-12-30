"""Исполнитель отложенных задач из scheduled_jobs: дозапрос, сверка, сброс LastSeen (NFR-4, NFR-5; AGENTS 3, п. 5).

Задачи берутся через SELECT ... FOR UPDATE SKIP LOCKED, поэтому две реплики воркера не возьмут одну задачу.
Таймеры эскалации (этап 4) пойдут через этот же исполнитель.
"""

import random
from collections.abc import Mapping
from datetime import timedelta
from typing import Protocol
from uuid import UUID

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, JobsUnitOfWorkFactory, NewJob

logger = structlog.get_logger(__name__)

MAX_RETRY_DELAY_SEC = 300
"""Потолок паузы между повторами: даже после долгого простоя PFT задача проверяется раз в 5 минут."""


class JobHandler(Protocol):
    """Обработчик задачи одного вида."""

    @property
    def periodic(self) -> bool:
        """True — задача периодическая: её не бросают после лимита попыток, иначе цепочка запусков оборвётся."""
        ...

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Выполняет задачу. Возвращает следующую задачу (для периодических) или None."""
        ...


def handler_key(kind: JobKind, scope: str | None = None) -> str:
    """Ключ выбора обработчика: вид задачи и, для сверки, её область (units_state / units_registry)."""
    if scope is None:
        return kind.value
    return f"{kind.value}:{scope}"


class RunDueJobs:
    """Берёт пачку наступивших задач и выполняет их по очереди.

    partition — своя очередь, например уведомления одного канала (FR-50); None — все задачи своих видов.
    """

    def __init__(
        self, unit_of_work: JobsUnitOfWorkFactory, handlers: Mapping[str, JobHandler], clock: Clock,
        partition: Mapping[str, str] | None = None,
    ) -> None:  # fmt: skip
        self._unit_of_work = unit_of_work
        self._partition = None if partition is None else dict(partition)
        self._handlers = dict(handlers)
        self._kinds = sorted({JobKind(key.split(":", 1)[0]) for key in self._handlers})
        self._clock = clock
        self._unsettled: dict[UUID, ClaimedJob] = {}

    async def execute(self, limit: int) -> int:
        """Выполняет до limit задач и возвращает, сколько взято в работу (0 — можно подождать)."""
        await self._requeue_interrupted()
        async with self._unit_of_work() as unit_of_work:
            claimed = await unit_of_work.jobs.claim_due(self._kinds, limit, self._partition)
            # До commit: если связь с БД оборвётся на нём, задачи могут остаться за нами.
            self._unsettled = {job.id: job for job in claimed}
            await unit_of_work.commit()
        for job in claimed:
            await self._run_one(job)
            del self._unsettled[job.id]
        return len(claimed)

    async def _requeue_interrupted(self) -> None:
        # Сбой БД посреди пачки: без этого её задачи, в том числе срочные уведомления, ждали бы конца аренды (10 минут).
        # Пауза растёт с попытками: если итог не записывается всегда, уведомление не уйдёт много раз подряд.
        if not self._unsettled:
            return
        async with self._unit_of_work() as unit_of_work:
            for job in self._unsettled.values():
                run_at = self._clock.now() + _retry_delay(job.attempt)
                await unit_of_work.jobs.requeue_interrupted(job.id, run_at, "итог задачи не записан: сбой БД")
            await unit_of_work.commit()
        logger.warning("interrupted_jobs_requeued", count=len(self._unsettled))
        self._unsettled = {}

    async def _run_one(self, job: ClaimedJob) -> None:
        handler = self._handlers[handler_key(job.kind, job.arguments.get("scope"))]
        structlog.contextvars.bind_contextvars(job_id=str(job.id), job_kind=job.kind.value)
        try:
            follow_up = await handler.execute(job)
        except Exception as error:  # любая ошибка задачи — повтор позже, а не падение воркера (AGENTS 9.3)
            await self._handle_failure(job, handler, error)
            return
        finally:
            structlog.contextvars.unbind_contextvars("job_id", "job_kind")
        async with self._unit_of_work() as unit_of_work:
            # Сначала завершаем задачу, потом ставим следующую: у них один dedup_key.
            await unit_of_work.jobs.complete(job.id)
            if follow_up is not None:
                await unit_of_work.jobs.schedule(follow_up)
            await unit_of_work.commit()

    async def _handle_failure(self, job: ClaimedJob, handler: JobHandler, error: Exception) -> None:
        reason = f"{type(error).__name__}: {error}"
        async with self._unit_of_work() as unit_of_work:
            if job.attempt >= job.max_attempts and not handler.periodic:
                await unit_of_work.jobs.fail(job.id, reason)
                logger.error("job_failed", job_id=str(job.id), kind=job.kind.value, attempt=job.attempt, error=reason)
            else:
                run_at = self._clock.now() + _retry_delay(job.attempt)
                await unit_of_work.jobs.retry_later(job.id, run_at, reason)
                logger.warning("job_retry_scheduled", job_id=str(job.id), kind=job.kind.value,
                               attempt=job.attempt, error=reason)  # fmt: skip
            await unit_of_work.commit()


def _retry_delay(attempt: int) -> timedelta:
    # Экспоненциальная пауза со случайной добавкой: реплики не бьют в PFT одновременно (AGENTS 9.3).
    base_sec = min(2 ** min(attempt, 10), MAX_RETRY_DELAY_SEC)
    return timedelta(seconds=base_sec + random.uniform(0, 1))  # не криптография, а разброс
