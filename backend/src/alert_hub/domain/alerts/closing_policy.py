"""Политика закрытия алерта по типу: all_required или any (FR-32; AGENTS 4, п. 5)."""

from collections.abc import Sequence

from alert_hub.domain.alerts.statuses import AssignmentStatus, ClosingPolicy
from alert_hub.domain.models.alert import AlertAssignment

_SUPERSEDED = frozenset({AssignmentStatus.REASSIGNED})
"""Переназначенный получатель заменён новым назначением с тем же флагом required (FR-35) и не учитывается."""


def is_closing_policy_satisfied(policy: ClosingPolicy, assignments: Sequence[AlertAssignment]) -> bool:
    """True, если по политике алерт можно закрыть (событие resolved_by_policy).

    all_required — все обязательные получатели ответили resolved; без обязательных не закрывается.
    any — хватит одного resolved от любого получателя.
    """
    active = [assignment for assignment in assignments if assignment.status not in _SUPERSEDED]
    if policy is ClosingPolicy.ANY:
        return any(assignment.status is AssignmentStatus.RESOLVED for assignment in active)
    required = [assignment for assignment in active if assignment.required]
    if not required:
        return False
    return all(assignment.status is AssignmentStatus.RESOLVED for assignment in required)
