"""Как реакция получателя меняет статус алерта: события журнала по диаграмме 4.6 (FR-31, FR-32; AGENTS 3, п. 7).

Статус алерта не присваивается: функция только говорит, какие события записать, а статус выводит журнал.
"""

from collections.abc import Sequence

from alert_hub.domain.alerts.closing_policy import is_closing_policy_satisfied
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, ClosingPolicy
from alert_hub.domain.models.alert import AlertAssignment

RESPONDED_STATUSES: frozenset[AssignmentStatus] = frozenset(
    {AssignmentStatus.ACKNOWLEDGED, AssignmentStatus.IN_PROGRESS, AssignmentStatus.RESOLVED}
)
"""Статусы получателя, которые значат «кто-то взялся за алерт»: алерт переходит в acknowledged (4.6)."""

_AWAITING_RESPONSE = frozenset({AlertStatus.NOTIFIED, AlertStatus.ESCALATED})


def alert_events_after_reaction(
    status: AlertStatus, reacted: AssignmentStatus, policy: ClosingPolicy, assignments: Sequence[AlertAssignment]
) -> tuple[AlertEvent, ...]:
    """События алерта после реакции. assignments — все получатели уже с новым статусом.

    1. Алерт ещё created (реакция пришла раньше, чем мы записали успешную доставку) — сначала notified:
       раз сотрудник реагирует, уведомление до него дошло.
    2. Получатель взялся за алерт — acknowledged.
    3. Политика закрытия выполнена (FR-32) — resolved_by_policy.
    """
    events: list[AlertEvent] = []
    current = status
    if current is AlertStatus.CREATED:
        events.append(AlertEvent.NOTIFIED)
        current = AlertStatus.NOTIFIED
    if reacted in RESPONDED_STATUSES and current in _AWAITING_RESPONSE:
        events.append(AlertEvent.ACKNOWLEDGED)
        current = AlertStatus.ACKNOWLEDGED
    if current is AlertStatus.ACKNOWLEDGED and is_closing_policy_satisfied(policy, assignments):
        events.append(AlertEvent.RESOLVED_BY_POLICY)
    return tuple(events)
