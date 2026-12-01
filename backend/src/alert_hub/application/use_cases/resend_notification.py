"""Повтор уведомления получателю: POST /alerts/{id}/assignments/{id}/resend (D-2; AGENTS 4, п. 29).

Нужен дежурному, когда получатель говорит «ничего не пришло». Отправка, как всегда, через scheduled_jobs
(правило 3.10): здесь ставятся задачи первой попытки по основным каналам назначения и пишется AuditLog.
Если отправка по каналу уже стоит в очереди, второй не появится (dedup_key задачи).
"""

from dataclasses import dataclass
from uuid import UUID

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.use_cases.notification_jobs import SendTask
from alert_hub.domain.alerts.errors import AlertAlreadyClosedError, AlertNotFoundError
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ResendRequest:
    """Какому назначению какого алерта, кто и почему."""

    alert_id: UUID
    assignment_id: UUID
    actor: Actor
    reason: str


class ResendNotification:
    """Ставит повторную отправку одной транзакцией с записью в AuditLog."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, request: ResendRequest) -> int:
        """Возвращает число поставленных задач (0 — всё уже в очереди).

        Ошибки: AlertNotFoundError (404, нет алерта или назначение не его), AlertAlreadyClosedError (409).
        """
        async with self._unit_of_work() as store:
            alert = await store.alerts.lock(request.alert_id)
            assignment = await store.assignments.get_assignment(request.assignment_id)
            if alert is None or assignment is None or assignment.alert_id != alert.id:
                raise AlertNotFoundError("Алерт или его получатель не найден")
            if alert.status in CLOSED_ALERT_STATUSES:
                raise AlertAlreadyClosedError(f"Алерт {alert.id} уже закрыт: уведомлять не о чем")
            now = self._clock.now()
            scheduled = 0
            for channel in assignment.channels:
                scheduled += int(await store.jobs.schedule(SendTask(assignment.id, channel).to_job(now)))
            details = (("assignment_id", str(assignment.id)), ("scheduled", str(scheduled)))
            await store.audit.append(AuditRecord(request.actor, "assignment.resend", "alert", str(alert.id),
                                                 request.reason, details))  # fmt: skip
            await store.commit()
        logger.info("notification_resend", alert_id=str(alert.id), assignment_id=str(assignment.id), jobs=scheduled)
        return scheduled
