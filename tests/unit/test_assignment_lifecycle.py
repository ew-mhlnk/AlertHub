"""Машина состояний получателя (диаграмма 4.7 + AGENTS 4, п. 5, D-7) и политика закрытия (FR-32)."""

from uuid import uuid4

import pytest

from alert_hub.domain.alerts.assignment_lifecycle import apply_reaction, time_out
from alert_hub.domain.alerts.closing_policy import is_closing_policy_satisfied
from alert_hub.domain.alerts.errors import InvalidReactionTransitionError
from alert_hub.domain.alerts.statuses import AssignmentStatus, ClosingPolicy, Reaction
from alert_hub.domain.models.alert import AlertAssignment
from helpers.rules_builders import at

A, R = AssignmentStatus, Reaction

ALLOWED = [
    (A.PENDING, R.ACKNOWLEDGED, A.ACKNOWLEDGED),
    (A.PENDING, R.REASSIGNED, A.REASSIGNED),
    (A.PENDING, R.REJECTED, A.REJECTED),
    (A.ACKNOWLEDGED, R.IN_PROGRESS, A.IN_PROGRESS),
    (A.ACKNOWLEDGED, R.RESOLVED, A.RESOLVED),
    (A.ACKNOWLEDGED, R.REASSIGNED, A.REASSIGNED),
    (A.IN_PROGRESS, R.RESOLVED, A.RESOLVED),
    (A.IN_PROGRESS, R.REASSIGNED, A.REASSIGNED),
    (A.TIMED_OUT, R.ACKNOWLEDGED, A.ACKNOWLEDGED),
    (A.TIMED_OUT, R.IN_PROGRESS, A.IN_PROGRESS),
    (A.TIMED_OUT, R.RESOLVED, A.RESOLVED),
    (A.TIMED_OUT, R.REASSIGNED, A.REASSIGNED),
    (A.TIMED_OUT, R.REJECTED, A.REJECTED),
    (A.PENDING, R.HELP_REQUESTED, A.PENDING),
    (A.IN_PROGRESS, R.HELP_REQUESTED, A.IN_PROGRESS),
]

FORBIDDEN = [
    (A.PENDING, R.IN_PROGRESS),
    (A.PENDING, R.RESOLVED),
    (A.ACKNOWLEDGED, R.REJECTED),
    (A.RESOLVED, R.ACKNOWLEDGED),
    (A.REASSIGNED, R.RESOLVED),
    (A.REJECTED, R.HELP_REQUESTED),
]


@pytest.mark.parametrize(("status", "reaction", "expected"), ALLOWED)
def test_allowed_reactions(status: AssignmentStatus, reaction: Reaction, expected: AssignmentStatus) -> None:
    assert apply_reaction(status, reaction) is expected


@pytest.mark.parametrize(("status", "reaction"), FORBIDDEN)
def test_forbidden_reactions_raise(status: AssignmentStatus, reaction: Reaction) -> None:
    with pytest.raises(InvalidReactionTransitionError):
        apply_reaction(status, reaction)


def test_sla_times_out_only_pending() -> None:
    assert time_out(A.PENDING) is A.TIMED_OUT
    with pytest.raises(InvalidReactionTransitionError):
        time_out(A.ACKNOWLEDGED)


def _assignment(status: AssignmentStatus, required: bool = True) -> AlertAssignment:
    return AlertAssignment(uuid4(), uuid4(), uuid4(), level=0, required=required, status=status, sla_deadline=at(15))


def test_all_required_waits_for_every_required_recipient() -> None:
    three = [_assignment(A.RESOLVED), _assignment(A.RESOLVED), _assignment(A.ACKNOWLEDGED)]
    assert not is_closing_policy_satisfied(ClosingPolicy.ALL_REQUIRED, three)
    three[2] = _assignment(A.RESOLVED)
    assert is_closing_policy_satisfied(ClosingPolicy.ALL_REQUIRED, three)


def test_all_required_ignores_optional_and_reassigned_recipients() -> None:
    assignments = [_assignment(A.RESOLVED), _assignment(A.PENDING, required=False), _assignment(A.REASSIGNED)]
    assert is_closing_policy_satisfied(ClosingPolicy.ALL_REQUIRED, assignments)
    assert not is_closing_policy_satisfied(ClosingPolicy.ALL_REQUIRED, [_assignment(A.RESOLVED, required=False)])


def test_any_needs_one_resolved() -> None:
    assert not is_closing_policy_satisfied(ClosingPolicy.ANY, [_assignment(A.ACKNOWLEDGED)])
    assert is_closing_policy_satisfied(ClosingPolicy.ANY, [_assignment(A.PENDING), _assignment(A.RESOLVED, False)])
