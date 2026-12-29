"""График дежурств из справочника role_assignments: кто из роли на смене прямо сейчас (AGENTS 4, п. 11).

Формат поля role_assignments.duty_schedule (JSON):
    {"timezone": "Europe/Minsk", "shifts": [{"weekdays": [1, 2, 3, 4, 5], "from": "08:00", "to": "20:00"}]}
weekdays — дни недели по ISO (1 — понедельник). Смена через полночь («20:00»–«08:00») относится к дню начала.
Пустого графика нет: если поле не заполнено, сотрудник в роли всегда (фильтр необязательный).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class DutyScheduleError(ValueError):
    """График в справочнике записан с ошибкой: неизвестный часовой пояс, день недели или время."""


@dataclass(frozen=True, slots=True)
class DutyShift:
    """Смена: в какие дни недели и с какого по какое время (местное время графика)."""

    weekdays: frozenset[int]
    starts: time
    ends: time

    def covers(self, local: datetime) -> bool:
        """True — местный момент local попадает в смену (в том числе в её часть после полуночи)."""
        moment = local.time()
        if self.starts < self.ends:
            return local.isoweekday() in self.weekdays and self.starts <= moment < self.ends
        # Ночная смена: вечер дня начала или утро следующего дня.
        if local.isoweekday() in self.weekdays and moment >= self.starts:
            return True
        previous_day = (local - timedelta(days=1)).isoweekday()
        return previous_day in self.weekdays and moment < self.ends


@dataclass(frozen=True, slots=True)
class DutySchedule:
    """График дежурств сотрудника в роли. Время хранится в UTC (NFR-6), смены — в часовом поясе графика."""

    timezone: str
    shifts: tuple[DutyShift, ...]

    def is_on_duty(self, at: datetime) -> bool:
        """True — в момент at (UTC) сотрудник на смене."""
        local = at.astimezone(ZoneInfo(self.timezone))
        return any(shift.covers(local) for shift in self.shifts)


def parse_duty_schedule(raw: Mapping[str, object]) -> DutySchedule:
    """График из JSON справочника. Ошибка в данных — DutyScheduleError (молча не угадываем)."""
    timezone = raw.get("timezone")
    shifts = raw.get("shifts")
    if not isinstance(timezone, str) or not isinstance(shifts, list) or not shifts:
        raise DutyScheduleError("В графике нужны timezone и непустой список shifts")
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise DutyScheduleError(f"Неизвестный часовой пояс графика: {timezone}") from error
    return DutySchedule(timezone, tuple(_parse_shift(shift) for shift in shifts))


def _parse_shift(raw: object) -> DutyShift:
    if not isinstance(raw, Mapping):
        raise DutyScheduleError("Смена графика должна быть объектом")
    weekdays = raw.get("weekdays")
    if not isinstance(weekdays, Sequence) or not weekdays or not all(_is_weekday(day) for day in weekdays):
        raise DutyScheduleError("Выберите хотя бы один день недели (weekdays: числа от 1 до 7)")
    starts, ends = _parse_time(raw.get("from")), _parse_time(raw.get("to"))
    if starts == ends:
        raise DutyScheduleError("Смена нулевой длины: from и to совпадают")
    return DutyShift(frozenset(int(day) for day in weekdays), starts, ends)


def _is_weekday(day: object) -> bool:
    return isinstance(day, int) and not isinstance(day, bool) and 1 <= day <= 7


def _parse_time(raw: object) -> time:
    if not isinstance(raw, str):
        raise DutyScheduleError("Время смены — строка вида ЧЧ:ММ")
    try:
        parsed = time.fromisoformat(raw)
    except ValueError as error:
        raise DutyScheduleError(f"Время смены не разобрано: {raw}") from error
    if parsed.tzinfo is not None:
        raise DutyScheduleError(f"Время смены — без часового пояса, он задан в timezone: {raw}")
    return parsed
