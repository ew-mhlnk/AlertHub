"""Какой срок ответа показывает счётчик SLA (FR-40, FR-41; AGENTS 4, п. 7)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from alert_hub.domain.alerts.late_policy import Routing
from alert_hub.domain.alerts.response_deadline import current_deadline
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus
from alert_hub.domain.models.alert import AlertAssignment

T0 = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
PENDING, TIMED_OUT = AssignmentStatus.PENDING, AssignmentStatus.TIMED_OUT


def _assignment(level: int, status: AssignmentStatus, minutes: int) -> AlertAssignment:
    due_at = T0 + timedelta(minutes=minutes)
    return AlertAssignment(uuid4(), uuid4(), uuid4(), level, True, status, due_at, sla_sec=900)


def test_nearest_pending_deadline_wins() -> None:
    assignments = [_assignment(0, TIMED_OUT, 15), _assignment(1, PENDING, 40), _assignment(1, PENDING, 30)]
    deadline = current_deadline(AlertStatus.ESCALATED, assignments, Routing.NORMAL)
    assert deadline is not None
    assert (deadline.level, deadline.due_at, deadline.sla_sec) == (1, T0 + timedelta(minutes=30), 900)


def test_nobody_answered_and_levels_are_over_means_last_expired_deadline() -> None:
    assignments = [_assignment(0, TIMED_OUT, 15), _assignment(1, TIMED_OUT, 30)]
    deadline = current_deadline(AlertStatus.ESCALATED, assignments, Routing.NORMAL)
    assert deadline is not None and deadline.due_at == T0 + timedelta(minutes=30)


@pytest.mark.parametrize("answer", [AssignmentStatus.ACKNOWLEDGED, AssignmentStatus.IN_PROGRESS])
def test_taken_alert_has_no_deadline(answer: AssignmentStatus) -> None:
    assignments = [_assignment(0, TIMED_OUT, 15), _assignment(1, answer, 30)]
    assert current_deadline(AlertStatus.ACKNOWLEDGED, assignments, Routing.NORMAL) is None


def test_closed_and_unescalated_alerts_have_no_deadline() -> None:
    assignments = [_assignment(0, PENDING, 15)]
    assert current_deadline(AlertStatus.AUTO_RESOLVED, assignments, Routing.NORMAL) is None
    assert current_deadline(AlertStatus.NOTIFIED, assignments, Routing.WITHOUT_ESCALATION) is None
    assert current_deadline(AlertStatus.CREATED, [], Routing.NORMAL) is None
