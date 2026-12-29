"""Завести назначения по плану: строки alert_assignments, задачи отправки и таймеры SLA — одной транзакцией.

Общий шаг для первого уровня (AssignRecipients) и для каждого следующего (EscalateAssignment), поэтому
у нового уровня ровно те же уведомления и тот же таймер, что у первого (FR-40, FR-41; AGENTS 3, п. 10).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.use_cases.escalation_jobs import schedule_sla_timer
from alert_hub.application.use_cases.notification_jobs import schedule_initial_sends
from alert_hub.domain.alerts.assignment_lifecycle import TERMINAL_STATUSES
from alert_hub.domain.alerts.late_policy import Routing
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.notifications.assignment_plan import PlannedAssignment
from alert_hub.domain.notifications.duty_schedule import DutySchedule
from alert_hub.domain.notifications.working_time import add_working_time, next_working_moment


@dataclass(frozen=True, slots=True)
class AssignmentStart:
    """Кому из плана и как начинать: алерт, момент назначения и маршрут (Routing по late_policy).

    working_hours — если тип соблюдает рабочие часы, сообщение и отсчёт срока ждут открытия офиса (D-20).
    """

    alert_id: UUID
    now: datetime
    routing: Routing
    working_hours: DutySchedule | None = None


async def start_assignments(
    store: AlertsStore, start: AssignmentStart, planned: Sequence[PlannedAssignment]
) -> list[AlertAssignment]:
    """Создаёт назначения. Сотрудник, который уже активный получатель алерта, пропускается.

    Так водитель, который сам менеджер рейса, или менеджер, уже получивший алерт от второго водителя,
    не получают второе назначение (у сотрудника один статус и один SLA, FR-31).
    """
    active = await _active_employees(store, start.alert_id)
    created: list[AlertAssignment] = []
    for plan in planned:
        if plan.employee_id in active:
            continue
        assignment = _new_assignment(start, plan)
        await store.assignments.add_assignment(assignment)
        await _schedule(store, assignment, start)
        active.add(plan.employee_id)
        created.append(assignment)
    return created


async def _schedule(store: AlertsStore, assignment: AlertAssignment, start: AssignmentStart) -> None:
    # Тихий маршрут: алерт сразу закрыт, срочные сообщения не нужны — ответственным уйдёт тихое письмо (FR-44).
    if start.routing is Routing.SILENT:
        return
    await schedule_initial_sends(store.jobs, assignment, next_working_moment(start.working_hours, start.now))
    if start.routing is Routing.NORMAL:
        await schedule_sla_timer(store.jobs, assignment)


async def _active_employees(store: AlertsStore, alert_id: UUID) -> set[UUID]:
    assignments = await store.assignments.list_assignments(alert_id)
    return {assignment.employee_id for assignment in assignments if assignment.status not in TERMINAL_STATUSES}


def _new_assignment(start: AssignmentStart, plan: PlannedAssignment) -> AlertAssignment:
    return AlertAssignment(
        id=uuid4(),
        alert_id=start.alert_id,
        employee_id=plan.employee_id,
        level=plan.level,
        required=plan.required,
        status=AssignmentStatus.PENDING,
        sla_deadline=add_working_time(start.working_hours, start.now, timedelta(seconds=plan.sla_sec)),
        role=plan.role,
        sla_sec=plan.sla_sec,
        channels=plan.channels,
        fallback_channel=plan.fallback_channel,
    )
