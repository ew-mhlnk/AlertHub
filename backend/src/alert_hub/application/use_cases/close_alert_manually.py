"""Ручное закрытие алерта с причиной: POST /api/v1/alerts/{id}/close (AGENTS 4, п. 10; FR-3…FR-6).

Статус не присваивается: в журнал пишется closed_manually, и функция вычисления статуса даёт resolved
с resolution = manual. Действие пишется в AuditLog, ещё не отправленные уведомления отменяются.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.use_cases.notification_jobs import cancel_pending_sends
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.errors import AlertAlreadyClosedError, AlertNotFoundError
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.models.alert import Alert, AlertAssignment

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ManualClose:
    """Что закрыть, кто закрывает и почему (причина обязательна)."""

    alert_id: UUID
    actor: Actor
    reason: str


@dataclass(frozen=True, slots=True)
class ClosedAlert:
    """Закрытый алерт и его получатели — для ответа AlertDetails."""

    alert: Alert
    assignments: Sequence[AlertAssignment]


class CloseAlertManually:
    """Закрывает открытый алерт одной транзакцией: журнал, AuditLog, отмена отправок."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, journal: RecordAlertEvent, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._journal = journal
        self._clock = clock

    async def execute(self, request: ManualClose) -> ClosedAlert:
        """Возвращает закрытый алерт. Ошибки: AlertNotFoundError (404), AlertAlreadyClosedError (409)."""
        async with self._unit_of_work() as store:
            alert = await store.alerts.lock(request.alert_id)
            if alert is None:
                raise AlertNotFoundError(f"Алерт {request.alert_id} не найден")
            if alert.status in CLOSED_ALERT_STATUSES:
                raise AlertAlreadyClosedError(f"Алерт {request.alert_id} уже закрыт")
            change = AlertChange(alert, AlertEvent.CLOSED_MANUALLY, self._clock.now(),
                                 (("reason", request.reason),), request.actor)  # fmt: skip
            closed = await self._journal.execute(store, change)
            audit = AuditRecord(request.actor, "alert.close", "alert", str(alert.id), request.reason)
            await store.audit.append(audit)
            assignments = await store.assignments.list_assignments(alert.id)
            await cancel_pending_sends(store.jobs, assignments)
            await store.commit()
        logger.warning("alert_closed_manually", alert_id=str(closed.id), actor_type=request.actor.type.value)
        return ClosedAlert(closed, assignments)
