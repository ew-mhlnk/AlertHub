"""Переназначение: новый получатель вместо ответившего reassigned (FR-35; AGENTS 4, п. 5).

Новое назначение — тот же уровень и флаг required, новый отсчёт SLA, свои задачи отправки и свой таймер SLA.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from alert_hub.application.ports.notifications import NotificationStore
from alert_hub.application.use_cases.escalation_jobs import schedule_sla_timer
from alert_hub.application.use_cases.notification_jobs import schedule_initial_sends
from alert_hub.domain.alerts.assignment_lifecycle import TERMINAL_STATUSES
from alert_hub.domain.alerts.errors import ReassignTargetError
from alert_hub.domain.alerts.late_policy import Routing, routing_for
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.notifications.working_time import add_working_time, next_working_moment


async def check_reassign_target(store: NotificationStore, source: AlertAssignment, target_id: UUID | None) -> UUID:
    """Проверяет нового получателя до любых изменений: он известен, активен и ещё не получатель алерта.

    Ошибка — ReassignTargetError (ответ 422): реакция не применяется вовсе.
    """
    if target_id is None:
        raise ReassignTargetError("Для reassigned нужен новый получатель")
    employee = await store.employees.get(target_id)
    if employee is None or not employee.active or employee.pseudonymized_at is not None:
        raise ReassignTargetError("Новый получатель неизвестен или неактивен")
    for assignment in await store.assignments.list_assignments(source.alert_id):
        if assignment.employee_id == target_id and assignment.status not in TERMINAL_STATUSES:
            raise ReassignTargetError("Сотрудник уже получатель этого алерта")
    return target_id


async def reassign(
    store: NotificationStore, source: AlertAssignment, target_id: UUID, now: datetime
) -> AlertAssignment:
    """Создаёт назначение новому получателю и ставит ему уведомления в той же транзакции (AGENTS 3, п. 10)."""
    alert = await store.alerts.get(source.alert_id)
    alert_type = None if alert is None else await store.alert_types.get(alert.type_code)
    hours = None if alert_type is None else alert_type.working_hours
    assignment = replace(
        source,
        id=uuid4(),
        employee_id=target_id,
        status=AssignmentStatus.PENDING,
        sla_deadline=add_working_time(hours, now, timedelta(seconds=source.sla_sec)),
        reacted_at=None,
        reacted_via=None,
        comment=None,
        reassigned_from_id=source.id,
        version=0,
    )
    await store.assignments.add_assignment(assignment)
    await schedule_initial_sends(store.jobs, assignment, next_working_moment(hours, now))
    # Новый получатель живёт по тому же маршруту, что и алерт: без таймера для late notify_without_escalation.
    if alert is None or alert_type is None or routing_for(alert_type, alert.late) is Routing.NORMAL:
        await schedule_sla_timer(store.jobs, assignment)
    return assignment
