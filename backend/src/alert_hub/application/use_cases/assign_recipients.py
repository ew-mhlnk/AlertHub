"""Назначить получателей нового алерта по матрице «тип × роль × уровень» и поставить отправку (FR-30, FR-31).

Назначение по каждому сотруднику отдельно: у каждого свой статус реакции и свой SLA (FR-31, FR-40).
Задачи отправки пишутся в той же транзакции, что и алерт (AGENTS 3, п. 10).
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import structlog

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.notification_jobs import schedule_initial_sends
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.assignment_plan import PlannedAssignment, plan_assignments
from alert_hub.domain.notifications.recipient_rule import TRIP_ROLES, RecipientRule, first_level_rules

logger = structlog.get_logger(__name__)


class AssignRecipients:
    """Создаёт AlertAssignment для первого уровня матрицы. Следующие уровни добавляет эскалация (этап 4)."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def execute(self, store: AlertsStore, alert: Alert, alert_type: AlertType) -> int:
        """Возвращает число назначений. Ноль — некому сообщить: запись no_recipients в журнал (AGENTS 4, п. 11)."""
        now = self._clock.now()
        rules = first_level_rules(await store.recipients.rules_for(alert_type.code))
        members = await _members_by_role(store, alert, rules, now)
        planned = plan_assignments(rules, members)
        for plan in planned:
            assignment = _new_assignment(alert.id, plan, now)
            await store.assignments.add_assignment(assignment)
            await schedule_initial_sends(store.jobs, assignment, now)
        if not planned:
            roles = ",".join(rule.role.value for rule in rules)
            entry = TimelineEntry(uuid4(), alert.id, AlertEvent.NO_RECIPIENTS.value, now, details=(("roles", roles),))
            await store.timeline.append(entry)
        logger.info("alert_recipients_assigned", alert_id=str(alert.id), assignments=len(planned))
        return len(planned)


async def _members_by_role(
    store: AlertsStore, alert: Alert, rules: Sequence[RecipientRule], now: datetime
) -> dict[RecipientRole, Sequence[UUID]]:
    members: dict[RecipientRole, Sequence[UUID]] = {}
    for role in dict.fromkeys(rule.role for rule in rules):
        if role not in TRIP_ROLES:
            members[role] = await store.recipients.role_members(role, now)
        elif alert.trip_id is not None:
            members[role] = await store.recipients.trip_members(alert.trip_id, role)
    return members


def _new_assignment(alert_id: UUID, plan: PlannedAssignment, now: datetime) -> AlertAssignment:
    return AlertAssignment(
        id=uuid4(),
        alert_id=alert_id,
        employee_id=plan.employee_id,
        level=plan.level,
        required=plan.required,
        status=AssignmentStatus.PENDING,
        sla_deadline=now + timedelta(seconds=plan.sla_sec),
        role=plan.role,
        sla_sec=plan.sla_sec,
        channels=plan.channels,
        fallback_channel=plan.fallback_channel,
    )
