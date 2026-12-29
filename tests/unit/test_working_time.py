"""Рабочие часы (D-20): просьба ночью ждёт утра, срок ответа вне офиса не идёт, срочные алерты не ждут."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.duty_schedule import DutySchedule, parse_duty_schedule
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from alert_hub.domain.notifications.working_time import add_working_time, next_working_moment
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.rules_builders import alert_type, settings

OFFICE = parse_duty_schedule(
    {"timezone": "Europe/Minsk", "shifts": [{"weekdays": [1, 2, 3, 4, 5], "from": "08:30", "to": "17:00"}]}
)
HALF_HOUR = timedelta(minutes=30)


def _minsk(day: int, hour: int, minute: int = 0) -> datetime:
    """Январь 2027: 4-е — понедельник, 8-е — пятница. Минск — UTC+3."""
    return datetime(2027, 1, day, hour, minute, tzinfo=UTC) - timedelta(hours=3)


@pytest.mark.parametrize(
    ("at", "opens", "deadline"),
    [
        (_minsk(4, 10), _minsk(4, 10), _minsk(4, 10, 30)),
        (_minsk(4, 7), _minsk(4, 8, 30), _minsk(4, 9)),
        (_minsk(4, 16, 45), _minsk(4, 16, 45), _minsk(5, 8, 45)),  # 15 минут сегодня, 15 завтра
        (_minsk(4, 17), _minsk(5, 8, 30), _minsk(5, 9)),  # ровно в закрытие офис уже закрыт
        (_minsk(8, 23), _minsk(11, 8, 30), _minsk(11, 9)),  # вечер пятницы → понедельник
        (_minsk(9, 12), _minsk(11, 8, 30), _minsk(11, 9)),
    ],
)
def test_office_hours(at: datetime, opens: datetime, deadline: datetime) -> None:
    assert next_working_moment(OFFICE, at) == opens
    assert add_working_time(OFFICE, at, HALF_HOUR) == deadline


def test_without_schedule_time_runs_around_the_clock() -> None:
    night = _minsk(9, 3)
    assert (next_working_moment(None, night), add_working_time(None, night, HALF_HOUR)) == (night, night + HALF_HOUR)


def test_long_deadline_spans_several_days() -> None:
    # 8,5 рабочих часов в дне: 10 часов с понедельника 8:30 кончаются во вторник в 10:00.
    assert add_working_time(OFFICE, _minsk(4, 8, 30), timedelta(hours=10)) == _minsk(5, 10)


def test_night_and_overlapping_shifts() -> None:
    shifts = [
        {"weekdays": [1], "from": "20:00", "to": "08:00"},
        {"weekdays": [2], "from": "07:00", "to": "09:00"},
    ]
    schedule = parse_duty_schedule({"timezone": "Europe/Minsk", "shifts": shifts})
    assert next_working_moment(schedule, _minsk(5, 3)) == _minsk(5, 3)
    assert add_working_time(schedule, _minsk(5, 6), timedelta(hours=3)) == _minsk(5, 9)  # 7–8 посчитан один раз


class _Clock:
    def __init__(self, now: datetime) -> None:
        self.moment = now

    def now(self) -> datetime:
        return self.moment


async def _open(store: InMemoryIngestion, clock: _Clock, hours: DutySchedule | None) -> Alert:
    code = "TECH-TRIP-DATES"
    store.notifications.rules[code] = [
        RecipientRule(code, 0, RecipientRole.ADMIN, 1800, True, (Channel.TELEGRAM,), None)
    ]
    kind = replace(alert_type(code, settings()), working_hours=hours)
    store.rules.alert_types[code] = kind
    async with store.unit_of_work() as unit:
        opener = OpenAlert(clock, AssignRecipients(clock), RecordAlertEvent(clock))
        alert = await opener.execute(unit, NewAlert(kind, code, clock.now(), 1), ())
        await unit.commit()
    return alert


async def _close(store: InMemoryIngestion, clock: _Clock, alert: Alert) -> None:
    async with store.unit_of_work() as unit:
        change = AlertChange(alert, AlertEvent.AUTO_RESOLVED, clock.now(), ())
        await RecordAlertEvent(clock).execute(unit, change)
        await unit.commit()


def _runs(store: InMemoryIngestion, kind: JobKind) -> list[tuple[datetime, str]]:
    return [(stored.job.run_at, stored.status) for stored in store.jobs_of(kind)]


async def test_saturday_request_waits_for_monday() -> None:
    store, clock = InMemoryIngestion(), _Clock(_minsk(9, 12))
    store.notifications.role_members[RecipientRole.ADMIN] = [store.notifications.add_employee("Анна")]
    await _open(store, clock, OFFICE)
    assert _runs(store, JobKind.SEND_NOTIFICATION) == [(_minsk(11, 8, 30), "pending")]
    assert _runs(store, JobKind.ESCALATION) == [(_minsk(11, 9), "pending")]


async def test_round_the_clock_type_does_not_wait() -> None:
    store, clock = InMemoryIngestion(), _Clock(_minsk(9, 12))
    store.notifications.role_members[RecipientRole.ADMIN] = [store.notifications.add_employee("Анна")]
    await _open(store, clock, None)
    assert _runs(store, JobKind.SEND_NOTIFICATION) == [(_minsk(9, 12), "pending")]
    assert _runs(store, JobKind.ESCALATION) == [(_minsk(9, 12, 30), "pending")]


async def test_request_filled_during_the_night_is_never_sent() -> None:
    store, clock = InMemoryIngestion(), _Clock(_minsk(9, 12))
    store.notifications.role_members[RecipientRole.ADMIN] = [store.notifications.add_employee("Анна")]
    alert = await _open(store, clock, OFFICE)
    clock.moment = _minsk(9, 13)
    await _close(store, clock, alert)
    # Ни самой просьбы, ни письма «закрылся сам»: человек о ней не знал.
    assert [status for _, status in _runs(store, JobKind.SEND_NOTIFICATION)] == ["cancelled"]


async def test_mail_about_closing_waits_for_morning() -> None:
    store, clock = InMemoryIngestion(), _Clock(_minsk(4, 16))
    store.notifications.role_members[RecipientRole.ADMIN] = [store.notifications.add_employee("Анна")]
    alert = await _open(store, clock, OFFICE)
    clock.moment = _minsk(4, 22)
    await _close(store, clock, alert)
    assert _runs(store, JobKind.SEND_NOTIFICATION)[-1] == (_minsk(5, 8, 30), "pending")
