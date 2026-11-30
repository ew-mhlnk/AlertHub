"""Правила эскалации по получателю: куда идти дальше и как это отражается на статусе алерта (FR-40…FR-43).

Чистая логика без БД: сценарий эскалации (application/use_cases/escalate_assignment.py) только спрашивает здесь
«какой уровень следующий», «все ли обязательные отказались» и «какое событие записать в журнал».
"""

from collections.abc import Sequence
from enum import StrEnum

from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.notifications.recipient_rule import RecipientRule


class EscalationReason(StrEnum):
    """Почему эскалируем назначение.

    sla_expired — получатель не ответил за SLA (FR-40); help_requested — попросил помощи (FR-43);
    all_rejected — все обязательные получатели уровня ответили «не моя зона» (AGENTS 4, п. 5).
    """

    SLA_EXPIRED = "sla_expired"
    HELP_REQUESTED = "help_requested"
    ALL_REJECTED = "all_rejected"


def next_level_rules(rules: Sequence[RecipientRule], current_level: int) -> tuple[RecipientRule, ...]:
    """Строки матрицы ближайшего уровня выше current_level (FR-41). Пусто — выше никого нет.

    Уровни в справочнике могут идти с пропусками (0, 1, 5): берём ближайший существующий, а не current + 1.
    """
    higher_levels = [rule.level for rule in rules if rule.level > current_level]
    if not higher_levels:
        return ()
    next_level = min(higher_levels)
    return tuple(rule for rule in rules if rule.level == next_level)


def all_required_rejected(assignments: Sequence[AlertAssignment], level: int) -> bool:
    """True — все обязательные получатели уровня ответили rejected (AGENTS 4, п. 5).

    Переназначенные не считаются: их заменило новое назначение с тем же флагом required (FR-35).
    Уровень без обязательных получателей так не эскалируется: отказ необязательного ни на что не влияет.
    """
    required = [
        assignment
        for assignment in assignments
        if assignment.level == level and assignment.required and assignment.status is not AssignmentStatus.REASSIGNED
    ]
    if not required:
        return False
    return all(assignment.status is AssignmentStatus.REJECTED for assignment in required)


def escalation_event(status: AlertStatus, source: AlertAssignment) -> AlertEvent:
    """Какое событие записать в журнал алерта при эскалации назначения source (диаграмма 4.6).

    escalated меняет статус алерта: notified → escalated («SLA истёк»), escalated → escalated («следующий
    уровень»), acknowledged → escalated только если не ответил обязательный получатель. В остальных случаях
    (алерт ещё created — доставка не подтверждена, или промолчал необязательный при уже принятом алерте)
    статус не меняется, а в журнал пишется level_added: новый уровень всё равно подключён (AGENTS 4, п. 26).
    """
    if status is AlertStatus.ACKNOWLEDGED and not source.required:
        return AlertEvent.LEVEL_ADDED
    if can_apply(status, AlertEvent.ESCALATED):
        return AlertEvent.ESCALATED
    return AlertEvent.LEVEL_ADDED
