"""Отправка одного уведомления по задаче scheduled_jobs: подготовка, вызов канала, журнал и следующий шаг.

FR-50…FR-53; AGENTS 3, п. 10. Внешний канал вызывается вне транзакции: сначала в БД готовится всё,
что нужно (ссылка реакции), затем отправка, затем результат и следующая задача пишутся одной транзакцией.
Если процесс упадёт между отправкой и записью, задачу возьмут снова по истечении аренды — уведомление может
прийти дважды, но не потеряется (at-least-once).
"""

import structlog

from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.use_cases.notification_jobs import SendTask
from alert_hub.application.use_cases.prepare_notification import PrepareNotification
from alert_hub.application.use_cases.record_delivery import DeliveryReport, RecordDelivery

logger = structlog.get_logger(__name__)


class SendNotification:
    """Обработчик задачи send_notification (одна попытка по одному каналу)."""

    periodic = False

    def __init__(self, prepare: PrepareNotification, record: RecordDelivery) -> None:
        self._prepare = prepare
        self._record = record

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает None: следующую попытку ставит RecordDelivery в одной транзакции с журналом."""
        task = SendTask.from_job(job)
        structlog.contextvars.bind_contextvars(assignment_id=str(task.assignment_id), channel=task.channel.value)
        try:
            prepared = await self._prepare.execute(task)
            if prepared is None:
                return None
            result = await prepared.dispatch.deliver()
            logger.info("notification_attempt", attempt=task.attempt, status=result.status.value, error=result.error)
            await self._record.execute(DeliveryReport(job.id, task, prepared.recipient, result))
            return None
        finally:
            structlog.contextvars.unbind_contextvars("assignment_id", "channel")
