"""Что сделать сразу после закрытия алерта: отменить эскалации и отправки, при авто-закрытии — тихое письмо.

FR-44: «авто-закрытие отменяет все запланированные эскалации и отправляет тихое уведомление на email
ответственным». Ручное закрытие и закрытие политикой тоже отменяют таймеры (AGENTS 4, п. 10): закрытый алерт
никого не должен поднимать. Всё — в транзакции закрытия, поэтому таймер не сработает «вдогонку».
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

import structlog

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.use_cases.escalation_jobs import cancel_sla_timers
from alert_hub.application.use_cases.notification_jobs import cancel_pending_sends, schedule_silent_resolve
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import Alert, AlertAssignment

logger = structlog.get_logger(__name__)


async def follow_up_closed_alert(store: AlertsStore, alert: Alert, event: AlertEvent, now: datetime) -> None:
    """Вызывается один раз — когда событие перевело алерт из открытого в закрытый статус."""
    assignments = await store.assignments.list_assignments(alert.id)
    await cancel_sla_timers(store.jobs, assignments)
    await cancel_pending_sends(store.jobs, assignments)
    if event is not AlertEvent.AUTO_RESOLVED:
        return
    responsible = _responsible(assignments)
    for assignment in responsible:
        await schedule_silent_resolve(store.jobs, assignment, now)
    logger.info("alert_closed_silent_mail_scheduled", alert_id=str(alert.id), recipients=len(responsible))


def _responsible(assignments: Sequence[AlertAssignment]) -> list[AlertAssignment]:
    # Одно письмо на сотрудника. Переназначивший передал алерт другому — ему письмо не нужно (FR-35).
    latest_by_employee: dict[UUID, AlertAssignment] = {}
    for assignment in assignments:
        if assignment.status is AssignmentStatus.REASSIGNED:
            continue
        latest_by_employee[assignment.employee_id] = assignment
    return list(latest_by_employee.values())
