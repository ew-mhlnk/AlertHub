"""Как реакция получателя влияет на эскалацию (FR-43, диаграмма 9; AGENTS 4, п. 5).

- Ответил (acknowledged, in_progress, resolved, reassigned, rejected) — его таймер SLA отменяется.
- help_requested — следующий уровень подключается сразу, не дожидаясь SLA; сам получатель остаётся в работе.
- Все обязательные получатели уровня ответили rejected — эскалация как при истёкшем SLA.
"""

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.use_cases.escalate_assignment import EscalateAssignment
from alert_hub.application.use_cases.escalation_jobs import EscalationRequest, cancel_sla_timers
from alert_hub.domain.alerts.escalation import EscalationReason, all_required_rejected
from alert_hub.domain.alerts.statuses import Reaction
from alert_hub.domain.models.alert import AlertAssignment


async def escalate_after_reaction(
    store: AlertsStore, escalate: EscalateAssignment, reacted: AlertAssignment, reaction: Reaction
) -> None:
    """Вызывается в транзакции реакции, когда алерт ещё открыт (закрытый алерт всё отменил сам)."""
    if reaction is Reaction.HELP_REQUESTED:
        await escalate.execute(store, EscalationRequest(reacted.id, EscalationReason.HELP_REQUESTED))
        return
    await cancel_sla_timers(store.jobs, [reacted])
    if reaction is not Reaction.REJECTED:
        return
    assignments = await store.assignments.list_assignments(reacted.alert_id)
    if all_required_rejected(assignments, reacted.level):
        await escalate.execute(store, EscalationRequest(reacted.id, EscalationReason.ALL_REJECTED))
