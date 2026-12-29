"""Рабочие часы: когда можно сообщить и когда истекает срок ответа, если вне офиса часы не идут (D-20).

График — тот же DutySchedule, что у дежурств. Нет графика — уведомления и SLA идут круглосуточно.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from itertools import count
from zoneinfo import ZoneInfo

from alert_hub.domain.notifications.duty_schedule import DutySchedule


def next_working_moment(schedule: DutySchedule | None, at: datetime) -> datetime:
    """Сам момент at, если офис открыт, иначе ближайшее открытие."""
    if schedule is None:
        return at
    return max(at, next(_intervals(schedule, at))[0])


def add_working_time(schedule: DutySchedule | None, at: datetime, duration: timedelta) -> datetime:
    """Момент, когда пройдёт duration рабочего времени: ночь и выходные в срок ответа не входят."""
    if schedule is None:
        return at + duration
    left = duration
    for starts, ends in _intervals(schedule, at):
        begins = max(starts, at)
        if left <= ends - begins:
            return begins + left
        left -= ends - begins
    raise AssertionError("Смены графика повторяются каждую неделю, перебор не кончается")


def _intervals(schedule: DutySchedule, at: datetime) -> Iterator[tuple[datetime, datetime]]:
    # Рабочие промежутки в UTC, которые кончаются позже at. Начинаем со вчерашнего дня: ночная смена могла не кончиться.
    zone = ZoneInfo(schedule.timezone)
    first_day = at.astimezone(zone).date() - timedelta(days=1)
    covered = at
    for offset in count():
        day = first_day + timedelta(days=offset)
        shifts = [shift for shift in schedule.shifts if day.isoweekday() in shift.weekdays]
        for shift in sorted(shifts, key=lambda item: item.starts):
            last_day = day if shift.starts < shift.ends else day + timedelta(days=1)
            starts = datetime.combine(day, shift.starts, zone).astimezone(UTC)
            ends = datetime.combine(last_day, shift.ends, zone).astimezone(UTC)
            if ends <= covered:
                continue
            # Смены могут пересекаться: общее время считаем один раз.
            yield max(starts, covered), ends
            covered = ends
