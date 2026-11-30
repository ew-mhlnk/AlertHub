"""Binding: к какому рейсу и заданию относится показание трекера в момент recorded_at (ТЗ 3.2, 5.7; AGENTS 4, пп. 4, 8).

Рейс ищется по периоду «трекер — рейс» (перецепки), а не по текущему прицепу, поэтому опоздавшее
показание попадает в тот рейс, на котором трекер стоял в момент записи (FR-12).
"""

from dataclasses import dataclass
from datetime import datetime

from alert_hub.domain.models.trip import Trip, TripLeg, TripUnitPeriod


@dataclass(frozen=True, slots=True)
class TripBinding:
    """Рейс и задание показания и границы, внутри которых показания относятся к тому же заданию.

    window_from / window_to ограничивают окно показаний для правил: данные прошлого задания
    или чужого рейса не должны влиять на критерии текущего (AGENTS 4, п. 8).
    leg = None — все задания рейса завершены или отменены: правила по критериям не проверяются.
    """

    trip: Trip
    leg: TripLeg | None
    window_from: datetime
    window_to: datetime | None


def period_at(periods: tuple[TripUnitPeriod, ...], unit_id: str, recorded_at: datetime) -> TripUnitPeriod | None:
    """Период трекера, в который попадает recorded_at: valid_from включительно, valid_to — нет."""
    for period in periods:
        if period.unit_id != unit_id or recorded_at < period.valid_from:
            continue
        if period.valid_to is None or recorded_at < period.valid_to:
            return period
    return None


def bind(trip: Trip, unit_id: str, recorded_at: datetime) -> TripBinding | None:
    """Привязывает показание к рейсу и активному заданию. None — трекер не стоял на этом рейсе.

    Допущение AGENTS 4, п. 8: активно первое по sequence задание, из геозоны выгрузки которого
    ещё не было выезда к моменту recorded_at. Отменённые задания пропускаются.
    """
    period = period_at(trip.unit_periods, unit_id, recorded_at)
    if period is None:
        return None
    window_from = period.valid_from
    for leg in sorted(trip.legs, key=lambda item: item.sequence):
        if leg.is_cancelled:
            continue
        if leg.completed_at is None or recorded_at < leg.completed_at:
            window_to = _earliest(period.valid_to, leg.completed_at)
            return TripBinding(trip=trip, leg=leg, window_from=window_from, window_to=window_to)
        # Показания прошлого задания не смешиваем с текущим: окно начинается с выезда из прошлой выгрузки.
        window_from = max(window_from, leg.completed_at)
    return TripBinding(trip=trip, leg=None, window_from=window_from, window_to=period.valid_to)


def _earliest(first: datetime | None, second: datetime | None) -> datetime | None:
    if first is None:
        return second
    if second is None:
        return first
    return min(first, second)


@dataclass(frozen=True, slots=True)
class LegWindow:
    """Часть периода трекера, относящаяся к одному заданию: since включительно, until — нет (None — открыт)."""

    since: datetime
    until: datetime | None


def leg_windows(trip: Trip, period: TripUnitPeriod) -> list[LegWindow]:
    """Окна заданий внутри периода трекера в том же порядке и с теми же границами, что у bind.

    Завершённые задания дают окно до выезда из своей выгрузки; первое незавершённое — до конца периода.
    Если все задания завершены или отменены, остаток периода — отдельное окно «без задания».
    """
    windows: list[LegWindow] = []
    since = period.valid_from
    for leg in sorted(trip.legs, key=lambda item: item.sequence):
        if leg.is_cancelled:
            continue
        if leg.completed_at is None:
            windows.append(LegWindow(since, period.valid_to))
            return windows
        until = _earliest(period.valid_to, leg.completed_at)
        if until is not None and until > since:
            windows.append(LegWindow(since, until))
        since = max(since, leg.completed_at)
    if period.valid_to is None or period.valid_to > since:
        windows.append(LegWindow(since, period.valid_to))
    return windows
