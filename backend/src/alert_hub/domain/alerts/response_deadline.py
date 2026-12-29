"""Какой срок ответа идёт по алерту сейчас: для счётчика SLA в списке и карточке (FR-40, FR-41)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from alert_hub.domain.alerts.late_policy import Routing
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, AlertStatus, AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment

_ANSWERED = frozenset({AssignmentStatus.ACKNOWLEDGED, AssignmentStatus.IN_PROGRESS, AssignmentStatus.RESOLVED})


@dataclass(frozen=True, slots=True)
class ResponseDeadline:
    """Срок ответа: уровень, чей ответ ждём, до какого момента и сколько всего давалось времени."""

    level: int
    due_at: datetime
    sla_sec: int


def current_deadline(
    status: AlertStatus, assignments: Sequence[AlertAssignment], routing: Routing
) -> ResponseDeadline | None:
    """Ближайший срок среди тех, чей ответ ещё ждём.

    Если не ответил никто и ждать больше некого, срок — последний из истёкших: алерт просрочен.
    None — алерт закрыт, его уже взяли в работу или он идёт без таймеров SLA (AGENTS 4, п. 7).
    """
    if status in CLOSED_ALERT_STATUSES or routing is not Routing.NORMAL:
        return None
    waiting = [item for item in assignments if item.status is AssignmentStatus.PENDING]
    if waiting:
        return _deadline(min(waiting, key=lambda item: item.sla_deadline))
    expired = [item for item in assignments if item.status is AssignmentStatus.TIMED_OUT]
    if not expired or any(item.status in _ANSWERED for item in assignments):
        return None
    return _deadline(max(expired, key=lambda item: item.sla_deadline))


def _deadline(assignment: AlertAssignment) -> ResponseDeadline:
    return ResponseDeadline(assignment.level, assignment.sla_deadline, assignment.sla_sec)
