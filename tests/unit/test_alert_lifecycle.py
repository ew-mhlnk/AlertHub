"""Машина состояний алерта (диаграмма 4.6 + ручное закрытие AGENTS 4, п. 10): статус выводится из журнала."""

from uuid import uuid4

import pytest

from alert_hub.domain.alerts.errors import InvalidAlertTransitionError
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert, create_alert
from alert_hub.domain.alerts.lifecycle import apply_event, can_apply, status_after, status_from_journal
from alert_hub.domain.alerts.statuses import AlertStatus, Resolution
from helpers.rules_builders import at, default_alert_types

E, S = AlertEvent, AlertStatus

ALLOWED = [
    (S.CREATED, E.NOTIFIED, S.NOTIFIED),
    (S.CREATED, E.AUTO_RESOLVED, S.AUTO_RESOLVED),
    (S.NOTIFIED, E.ACKNOWLEDGED, S.ACKNOWLEDGED),
    (S.NOTIFIED, E.ESCALATED, S.ESCALATED),
    (S.NOTIFIED, E.AUTO_RESOLVED, S.AUTO_RESOLVED),
    (S.ESCALATED, E.ESCALATED, S.ESCALATED),
    (S.ESCALATED, E.ACKNOWLEDGED, S.ACKNOWLEDGED),
    (S.ESCALATED, E.AUTO_RESOLVED, S.AUTO_RESOLVED),
    (S.ACKNOWLEDGED, E.RESOLVED_BY_POLICY, S.RESOLVED),
    (S.ACKNOWLEDGED, E.ESCALATED, S.ESCALATED),
    (S.ACKNOWLEDGED, E.CLOSED_MANUALLY, S.RESOLVED),
    (S.CREATED, E.CLOSED_MANUALLY, S.RESOLVED),
    (S.ESCALATED, E.VIOLATION_REPEATED, S.ESCALATED),
]

FORBIDDEN = [
    (S.CREATED, E.ACKNOWLEDGED),
    (S.CREATED, E.RESOLVED_BY_POLICY),
    (S.ACKNOWLEDGED, E.AUTO_RESOLVED),
    (S.RESOLVED, E.NOTIFIED),
    (S.AUTO_RESOLVED, E.CLOSED_MANUALLY),
    (S.AUTO_RESOLVED, E.VIOLATION_REPEATED),
    (S.CREATED, E.CREATED),
]


@pytest.mark.parametrize(("status", "event", "expected"), ALLOWED)
def test_allowed_transitions(status: AlertStatus, event: AlertEvent, expected: AlertStatus) -> None:
    assert can_apply(status, event)
    assert status_after(status, event) is expected


@pytest.mark.parametrize(("status", "event"), FORBIDDEN)
def test_forbidden_transitions_raise(status: AlertStatus, event: AlertEvent) -> None:
    assert not can_apply(status, event)
    with pytest.raises(InvalidAlertTransitionError):
        status_after(status, event)


def test_status_is_computed_from_journal() -> None:
    journal = [E.CREATED, E.NOTIFIED, E.ESCALATED, E.VIOLATION_REPEATED, E.ACKNOWLEDGED, E.RESOLVED_BY_POLICY]
    assert status_from_journal(journal) is S.RESOLVED


def test_journal_must_start_with_created() -> None:
    with pytest.raises(InvalidAlertTransitionError):
        status_from_journal([E.NOTIFIED])
    with pytest.raises(InvalidAlertTransitionError):
        status_from_journal([])


def _alert():  # type: ignore[no-untyped-def]
    alert_type = default_alert_types()["FR-1"]
    return create_alert(NewAlert(alert_type, "FR-1:trip:T:c1", at(10), directory_revision=3, unit_id="U1"))


def test_new_alert_is_created_with_type_severity_and_revision() -> None:
    alert = _alert()
    assert alert.status is S.CREATED
    assert (alert.severity, alert.directory_revision, alert.resolution) == (
        default_alert_types()["FR-1"].default_severity,
        3,
        None,
    )


def test_apply_event_sets_resolution_and_time_only_for_closing_events() -> None:
    alert = _alert()
    notified = apply_event(alert, E.NOTIFIED, at(11))
    assert (notified.status, notified.resolved_at) == (S.NOTIFIED, None)
    closed = apply_event(notified, E.AUTO_RESOLVED, at(30))
    assert (closed.status, closed.resolution, closed.resolved_at) == (S.AUTO_RESOLVED, Resolution.AUTO, at(30))
    manual = apply_event(alert, E.CLOSED_MANUALLY, at(40))
    assert (manual.status, manual.resolution) == (S.RESOLVED, Resolution.MANUAL)
    assert alert.status is S.CREATED, "исходный снимок не меняется"
    assert alert.id != uuid4()
