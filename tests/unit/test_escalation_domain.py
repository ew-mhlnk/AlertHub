"""Доменная логика эскалации: следующий уровень, общий отказ, событие журнала, маршрут по late_policy, дежурства.

FR-40…FR-43; AGENTS 4, пп. 5, 7, 11; NFR-10.
"""

from dataclasses import replace
from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from alert_hub.domain.alerts.escalation import all_required_rejected, escalation_event, next_level_rules
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.late_policy import Routing, closes_on_creation, routing_for
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, LatePolicy
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.duty_schedule import DutyScheduleError, DutyShift, parse_duty_schedule
from alert_hub.domain.notifications.recipient_rule import RecipientRule, starting_rules
from helpers.rules_builders import alert_type, settings

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)  # понедельник


def _rule(level: int, role: RecipientRole) -> RecipientRule:
    return RecipientRule("FR-2", level, role, 900, True, (Channel.MAIL,))


def _assignment(level: int, status: AssignmentStatus, required: bool = True) -> AlertAssignment:
    return AlertAssignment(uuid4(), uuid4(), uuid4(), level, required, status, NOW)


RULES = (_rule(0, RecipientRole.DRIVER), _rule(1, RecipientRole.MANAGER), _rule(5, RecipientRole.DISPATCHER))


def test_next_level_is_nearest_higher_level_even_with_gaps() -> None:
    assert [rule.role for rule in next_level_rules(RULES, 0)] == [RecipientRole.MANAGER]
    assert [rule.role for rule in next_level_rules(RULES, 1)] == [RecipientRole.DISPATCHER]
    assert next_level_rules(RULES, 5) == ()
    assert next_level_rules((), 0) == ()


def test_starting_rules_first_level_or_all_levels_for_fr3_fr4() -> None:
    assert [rule.level for rule in starting_rules(RULES, notify_all_levels=False)] == [0]
    assert [rule.level for rule in starting_rules(RULES, notify_all_levels=True)] == [0, 1, 5]


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        ((AssignmentStatus.REJECTED, AssignmentStatus.REJECTED), True),
        ((AssignmentStatus.REJECTED, AssignmentStatus.PENDING), False),
        ((AssignmentStatus.REJECTED, AssignmentStatus.REASSIGNED), True),  # заменённого не ждём
        ((AssignmentStatus.REASSIGNED,), False),  # обязательных не осталось — отказа нет
    ],
)
def test_all_required_rejected(statuses: tuple[AssignmentStatus, ...], expected: bool) -> None:
    assignments = [_assignment(0, status) for status in statuses]
    assert all_required_rejected(assignments, 0) is expected


def test_optional_and_other_levels_do_not_count_for_rejection() -> None:
    assignments = [
        _assignment(0, AssignmentStatus.REJECTED),
        _assignment(0, AssignmentStatus.PENDING, required=False),
        _assignment(1, AssignmentStatus.PENDING),
    ]
    assert all_required_rejected(assignments, 0) is True
    assert all_required_rejected([_assignment(0, AssignmentStatus.REJECTED, required=False)], 0) is False


@pytest.mark.parametrize(
    ("status", "required", "event"),
    [
        (AlertStatus.NOTIFIED, True, AlertEvent.ESCALATED),
        (AlertStatus.ESCALATED, False, AlertEvent.ESCALATED),
        (AlertStatus.ACKNOWLEDGED, True, AlertEvent.ESCALATED),
        (AlertStatus.ACKNOWLEDGED, False, AlertEvent.LEVEL_ADDED),
        (AlertStatus.CREATED, True, AlertEvent.LEVEL_ADDED),  # доставка не подтверждена — статус не трогаем
    ],
)
def test_escalation_event_follows_diagram_4_6(status: AlertStatus, required: bool, event: AlertEvent) -> None:
    assert escalation_event(status, _assignment(0, AssignmentStatus.TIMED_OUT, required)) is event


@pytest.mark.parametrize(
    ("late", "policy", "routing"),
    [
        (False, LatePolicy.AUTO_RESOLVE_WITH_REPORT, Routing.NORMAL),
        (True, LatePolicy.ESCALATE_NORMALLY, Routing.NORMAL),
        (True, LatePolicy.NOTIFY_WITHOUT_ESCALATION, Routing.WITHOUT_ESCALATION),
        (True, LatePolicy.AUTO_RESOLVE_WITH_REPORT, Routing.SILENT),
    ],
)
def test_routing_by_late_policy(late: bool, policy: LatePolicy, routing: Routing) -> None:
    kind = alert_type("FR-2", settings(), late_policy=policy)
    assert routing_for(kind, late) is routing
    assert closes_on_creation(kind, late) is (routing is Routing.SILENT)


def _schedule(shift_from: str, shift_to: str, weekdays: list[int]) -> dict[str, object]:
    return {"timezone": "Europe/Minsk", "shifts": [{"weekdays": weekdays, "from": shift_from, "to": shift_to}]}


def test_day_shift_in_local_time() -> None:
    schedule = parse_duty_schedule(_schedule("08:00", "20:00", [1, 2, 3, 4, 5]))
    assert schedule.is_on_duty(NOW)  # 15:00 по Минску, понедельник
    assert not schedule.is_on_duty(NOW.replace(hour=18))  # 21:00 по Минску
    assert not schedule.is_on_duty(datetime(2026, 11, 29, 12, 0, tzinfo=UTC))  # воскресенье


def test_night_shift_belongs_to_start_day() -> None:
    schedule = parse_duty_schedule(_schedule("20:00", "08:00", [7]))  # с вечера воскресенья
    assert schedule.is_on_duty(datetime(2026, 11, 29, 19, 0, tzinfo=UTC))  # вс 22:00
    assert schedule.is_on_duty(datetime(2026, 11, 30, 3, 0, tzinfo=UTC))  # пн 06:00
    assert not schedule.is_on_duty(datetime(2026, 11, 30, 19, 0, tzinfo=UTC))  # пн 22:00 — не его день


def test_shift_boundaries() -> None:
    shift = DutyShift(frozenset({1}), time(8), time(20))
    monday = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
    assert shift.covers(monday) and not shift.covers(monday.replace(hour=20))


@pytest.mark.parametrize(
    "raw",
    [
        {"shifts": [{"weekdays": [1], "from": "08:00", "to": "20:00"}]},
        {"timezone": "Mars/Base", "shifts": [{"weekdays": [1], "from": "08:00", "to": "20:00"}]},
        {"timezone": "UTC", "shifts": []},
        {"timezone": "UTC", "shifts": [{"weekdays": [8], "from": "08:00", "to": "20:00"}]},
        {"timezone": "UTC", "shifts": [{"weekdays": [1], "from": "8 утра", "to": "20:00"}]},
        {"timezone": "UTC", "shifts": [{"weekdays": [1], "from": "08:00", "to": "08:00"}]},
        {"timezone": "UTC", "shifts": ["всегда"]},
    ],
)
def test_invalid_schedule_is_explicit_error(raw: dict[str, object]) -> None:
    with pytest.raises(DutyScheduleError):
        parse_duty_schedule(raw)


def test_escalated_at_defaults_to_empty() -> None:
    assignment = _assignment(0, AssignmentStatus.PENDING)
    assert assignment.escalated_at is None
    assert replace(assignment, escalated_at=NOW).escalated_at == NOW
