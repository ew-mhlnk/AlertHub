"""Кого подключить при эскалации назначения: следующий уровень матрицы или, при общем отказе, admin.

FR-40, FR-41; AGENTS 4, пп. 5, 11. Матрица и роли читаются в момент эскалации: кто сейчас на дежурстве,
тот и получает алерт. SLA, каналы и обязательность нового получателя — из строки матрицы его уровня.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.use_cases.role_resolver import RoleQuery, RoleResolver
from alert_hub.domain.alerts.escalation import EscalationReason, next_level_rules
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.notifications.assignment_plan import PlannedAssignment, plan_assignments
from alert_hub.domain.notifications.recipient_rule import RecipientRule


@dataclass(frozen=True, slots=True)
class EscalationSource:
    """От кого и почему эскалируем, и на какой момент искать дежурных."""

    alert: Alert
    assignment: AlertAssignment
    reason: EscalationReason
    now: datetime


@dataclass(frozen=True, slots=True)
class NextLevel:
    """План следующего уровня.

    roles — какие роли искали (для журнала, если никого не нашли); exhausted — выше уровней нет и эскалировать
    некуда (по SLA и help_requested это нормальный конец лестницы, а не ошибка).
    """

    planned: tuple[PlannedAssignment, ...]
    roles: tuple[RecipientRole, ...]
    exhausted: bool = False


async def plan_next_level(store: AlertsStore, roles: RoleResolver, source: EscalationSource) -> NextLevel:
    """План назначений следующего уровня. При общем отказе на верхнем уровне — роль admin (AGENTS 4, п. 5)."""
    rules = next_level_rules(await store.recipients.rules_for(source.alert.type_code), source.assignment.level)
    if rules:
        wanted = tuple(dict.fromkeys(rule.role for rule in rules))
        return NextLevel(plan_assignments(rules, await _members(store, roles, source, wanted)), wanted)
    if source.reason is not EscalationReason.ALL_REJECTED:
        return NextLevel((), (), exhausted=True)
    admins = await _members(store, roles, source, (RecipientRole.ADMIN,))
    rule = _admin_rule(source.alert.type_code, source.assignment)
    return NextLevel(plan_assignments((rule,), admins), (RecipientRole.ADMIN,))


async def _members(
    store: AlertsStore, roles: RoleResolver, source: EscalationSource, wanted: Sequence[RecipientRole]
) -> dict[RecipientRole, Sequence[UUID]]:
    members: dict[RecipientRole, Sequence[UUID]] = {}
    for role in wanted:
        query = RoleQuery(source.alert, role, source.now, escalated_from=source.assignment.employee_id)
        members[role] = await roles.members(store.recipients, query)
    return members


def _admin_rule(alert_type_code: str, source: AlertAssignment) -> RecipientRule:
    # У admin нет строки в матрице этого типа: SLA и каналы берём у отказавшегося уровня — так admin узнаёт
    # об алерте теми же каналами и с тем же сроком, что и последний уровень матрицы. Реакция admin обязательна,
    # иначе алерт по all_required мог бы закрыться без ответственного (AGENTS 4, п. 5).
    return RecipientRule(
        alert_type_code=alert_type_code,
        level=source.level + 1,
        role=RecipientRole.ADMIN,
        sla_sec=source.sla_sec,
        reaction_required=True,
        channels=source.channels,
        fallback_channel=source.fallback_channel,
    )
