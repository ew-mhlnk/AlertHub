"""Назначить получателей нового алерта по матрице «тип × роль × уровень» и поставить отправку (FR-30, FR-31).

Назначение по каждому сотруднику отдельно: у каждого свой статус реакции и свой SLA (FR-31, FR-40).
Задачи отправки и таймеры SLA пишутся в той же транзакции, что и алерт (AGENTS 3, пп. 5, 10).
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID, uuid4

import structlog

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.role_resolver import RoleQuery, RoleResolver
from alert_hub.application.use_cases.start_assignments import AssignmentStart, start_assignments
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.late_policy import routing_for
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.assignment_plan import plan_assignments
from alert_hub.domain.notifications.recipient_rule import RecipientRule, starting_rules
from alert_hub.domain.notifications.working_time import next_working_moment

logger = structlog.get_logger(__name__)


class AssignRecipients:
    """Создаёт AlertAssignment для первого уровня матрицы, а для FR-3 / FR-4 — сразу для всех (FR-41, FR-42).

    Следующие уровни добавляет эскалация (EscalateAssignment) по таймеру SLA, help_requested или отказу.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._roles = RoleResolver()

    async def execute(self, store: AlertsStore, alert: Alert, alert_type: AlertType) -> int:
        """Возвращает число назначений. Ноль — некому сообщить: запись no_recipients в журнал (AGENTS 4, п. 11)."""
        now = self._clock.now()
        all_rules = await store.recipients.rules_for(alert_type.code)
        rules = starting_rules(all_rules, alert_type.notify_all_levels)
        # Дежурных ищем на момент сообщения: просьба, созданная ночью, уйдёт тем, кто на смене утром (D-20).
        notify_at = next_working_moment(alert_type.working_hours, now)
        members = await self._members_by_role(store, alert, rules, notify_at)
        start = AssignmentStart(alert.id, now, routing_for(alert_type, alert.late), alert_type.working_hours)
        created = await start_assignments(store, start, plan_assignments(rules, members))
        if not created:
            roles = ",".join(rule.role.value for rule in rules)
            entry = TimelineEntry(uuid4(), alert.id, AlertEvent.NO_RECIPIENTS.value, now, details=(("roles", roles),))
            await store.timeline.append(entry)
        logger.info("alert_recipients_assigned", alert_id=str(alert.id), assignments=len(created),
                    routing=start.routing.value)  # fmt: skip
        return len(created)

    async def _members_by_role(
        self, store: AlertsStore, alert: Alert, rules: Sequence[RecipientRule], now: datetime
    ) -> dict[RecipientRole, Sequence[UUID]]:
        members: dict[RecipientRole, Sequence[UUID]] = {}
        for role in dict.fromkeys(rule.role for rule in rules):
            members[role] = await self._roles.members(store.recipients, RoleQuery(alert, role, now))
        return members
