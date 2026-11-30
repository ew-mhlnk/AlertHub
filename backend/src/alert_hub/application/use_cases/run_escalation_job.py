"""EscalationScheduler: обработчик таймера SLA из scheduled_jobs (FR-40; NFR-4, NFR-5; AGENTS 3, п. 5).

Таймер лежит в PostgreSQL. Воркер берёт наступившие таймеры через SELECT ... FOR UPDATE SKIP LOCKED
(RunDueJobs), поэтому рестарт сервиса на 14-й минуте не теряет эскалацию на 15-й, а две реплики не
выполнят один таймер одновременно. Если реплика упала посреди работы, таймер возьмут снова после аренды —
сценарий эскалации идемпотентен и второй уровень не добавит дважды.
"""

import structlog

from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.use_cases.escalate_assignment import EscalateAssignment
from alert_hub.application.use_cases.escalation_jobs import EscalationRequest
from alert_hub.domain.alerts.errors import AlertNotFoundError

logger = structlog.get_logger(__name__)


class RunEscalationJob:
    """Обработчик задачи escalation: одна транзакция на один таймер."""

    periodic = False

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, escalate: EscalateAssignment) -> None:
        self._unit_of_work = unit_of_work
        self._escalate = escalate

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает None: следующие таймеры ставит сама эскалация вместе с новыми назначениями.

        Конфликт версий или сбой БД — исключение: RunDueJobs повторит задачу позже (AGENTS 9.3).
        """
        request = EscalationRequest.from_job(job)
        structlog.contextvars.bind_contextvars(assignment_id=str(request.assignment_id))
        try:
            async with self._unit_of_work() as store:
                outcome = await self._escalate.execute(store, request)
                await store.commit()
        except AlertNotFoundError:
            # Назначение или алерт удалены (например, при очистке по срокам): эскалировать нечего.
            logger.warning("escalation_target_missing")
            return None
        finally:
            structlog.contextvars.unbind_contextvars("assignment_id")
        logger.info("escalation_job_done", result=outcome.result.value)
        return None
