"""Эскалация и закрытие алерта, late_policy, FR-42 и RoleResolver поверх подделок.

ТЗ 9, этап 4; FR-42, FR-44; AGENTS 4, пп. 7, 10, 11.
"""

from dataclasses import replace
from datetime import UTC, datetime, time

from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, ClosingPolicy, LatePolicy, Reaction
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.duty_schedule import DutySchedule, DutyShift
from alert_hub.domain.notifications.template import TemplatePurpose
from helpers.escalation_stack import AlertOptions, EscalationScene

MAIL = Channel.MAIL


def _job_statuses(scene: EscalationScene, kind: JobKind) -> list[str]:
    return [item.status for item in scene.store.jobs_of(kind)]


async def test_auto_close_cancels_timers_and_sends_quiet_mail() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",))
    alert = await scene.open_escalating()
    await scene.run_channel(MAIL)
    await scene.record(alert.id, AlertEvent.AUTO_RESOLVED)
    assert _job_statuses(scene, JobKind.ESCALATION) == ["cancelled"]
    [quiet] = scene.pending_jobs()
    assert quiet["purpose"] == TemplatePurpose.SILENT_RESOLVE.value
    scene.make_due()
    assert await scene.run_timers() == 0
    await scene.run_channel(MAIL)
    first, letter = scene.channels[MAIL].sent
    assert first.reaction_url is not None
    assert letter.subject.startswith("Закрыт") and letter.reaction_url is None and letter.reactions == ()
    assert scene.by_level(alert.id, 1) == []


async def test_quiet_mail_failure_does_not_raise_tech_delivery() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",))
    alert = await scene.open_escalating()
    employees = scene.notifications.employees
    driver_id = scene.by_level(alert.id, 0)[0].employee_id
    employees[driver_id] = replace(employees[driver_id], email=None)
    await scene.record(alert.id, AlertEvent.AUTO_RESOLVED)
    await scene.run_channel(MAIL)
    assert [item.type_code for item in scene.store.rules.alerts] == ["FR-2"]


async def test_manual_close_cancels_timers_without_quiet_mail() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",))
    alert = await scene.open_escalating()
    await scene.record(alert.id, AlertEvent.CLOSED_MANUALLY)
    assert _job_statuses(scene, JobKind.ESCALATION) == ["cancelled"]
    assert scene.pending_jobs() == []


async def test_close_by_policy_cancels_timers_of_all_recipients() -> None:
    scene = EscalationScene()
    scene.ladder(("anna", "boris"), ("manager",))
    alert = await scene.open_escalating(AlertOptions(policy=ClosingPolicy.ANY))
    anna, _boris = scene.by_level(alert.id, 0)
    await scene.react(anna, Reaction.ACKNOWLEDGED)
    await scene.react(scene.by_level(alert.id, 0)[0], Reaction.RESOLVED)
    assert scene.alert(alert.id).status is AlertStatus.RESOLVED
    assert _job_statuses(scene, JobKind.ESCALATION) == ["cancelled", "cancelled"]


async def test_fr3_fr4_notify_all_levels_at_once() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",), ("dispatcher",))
    alert = await scene.open_escalating(AlertOptions(notify_all_levels=True))
    assert [item.level for item in scene.assignments(alert.id)] == [0, 1, 2]
    await scene.run_channel(MAIL)
    assert len(scene.channels[MAIL].sent) == 3
    scene.make_due()
    await scene.run_timers()  # SLA истекает у всех, но новых людей нет — все уже назначены
    assert len(scene.assignments(alert.id)) == 3


async def test_late_notify_without_escalation_has_no_timers() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",))
    options = AlertOptions(late=True, late_policy=LatePolicy.NOTIFY_WITHOUT_ESCALATION)
    alert = await scene.open_escalating(options)
    assert len(scene.pending_jobs()) == 1 and scene.pending_timers() == []
    [driver] = scene.by_level(alert.id, 0)
    await scene.react(driver, Reaction.HELP_REQUESTED)  # просьба о помощи — всегда эскалирует (FR-43)
    [manager] = scene.by_level(alert.id, 1)
    assert manager.status is AssignmentStatus.PENDING and scene.pending_timers() == []


async def test_late_auto_resolve_with_report_mails_quietly() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",))
    options = AlertOptions(late=True, late_policy=LatePolicy.AUTO_RESOLVE_WITH_REPORT)
    alert = await scene.open_escalating(options)
    assert scene.pending_jobs() == [] and scene.pending_timers() == []
    await scene.record(alert.id, AlertEvent.AUTO_RESOLVED)  # так закрывает ApplyRuleDecision
    [quiet] = scene.pending_jobs()
    assert quiet["purpose"] == "silent_resolve" and quiet["channel"] == "mail"


async def test_role_resolver_uses_duty_schedule() -> None:
    scene = EscalationScene()
    [_, [day, night]] = scene.ladder(("driver",), ("day", "night"))
    monday_day = DutyShift(frozenset({1}), time(8), time(20))
    sunday_night = DutyShift(frozenset({7}), time(20), time(8))
    scene.notifications.duty_schedules[day] = DutySchedule("UTC", (monday_day,))
    scene.notifications.duty_schedules[night] = DutySchedule("UTC", (sunday_night,))
    alert = await scene.open_escalating()
    scene.make_due()
    await scene.run_timers()  # NOW — понедельник 12:00 UTC
    assert datetime(2026, 11, 30, tzinfo=UTC).isoweekday() == 1
    assert [item.employee_id for item in scene.by_level(alert.id, 1)] == [day]


async def test_nobody_on_role_falls_back_to_supervisor() -> None:
    scene = EscalationScene()
    [[driver_id], _] = scene.ladder(("driver",), ())
    boss = scene.notifications.add_employee("boss", email="boss@example.test")
    employees = scene.notifications.employees
    employees[driver_id] = replace(employees[driver_id], supervisor_id=boss)
    alert = await scene.open_escalating()
    scene.make_due()
    await scene.run_timers()
    [assigned] = scene.by_level(alert.id, 1)
    assert assigned.employee_id == boss


async def test_nobody_at_all_raises_tech_delivery() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ())
    alert = await scene.open_escalating()
    scene.make_due()
    await scene.run_timers()
    assert scene.by_level(alert.id, 1) == []
    assert "no_recipients" in scene.events(alert.id)
    assert "TECH-DELIVERY" in [item.type_code for item in scene.store.rules.alerts]
    assert scene.by_level(alert.id, 0)[0].escalated_at is not None  # второй раз не пытаемся
