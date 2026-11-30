"""История «трекер — период» рейса: перецепка прицепа посреди рейса (ТЗ 5.7; AGENTS 4, п. 4)."""

from dataclasses import replace
from datetime import datetime

from alert_hub.domain.models.trip import TRIP_OPEN, Trip, TripUnitPeriod

_ONE_MICROSECOND = datetime.resolution


def next_unit_periods(
    periods: tuple[TripUnitPeriod, ...], unit_id: str | None, changed_at: datetime
) -> tuple[TripUnitPeriod, ...]:
    """Периоды после снимка рейса, в котором на рейсе стоит трекер unit_id.

    Тот же трекер — ничего не меняется. Другой трекер (перецепка) — текущий период закрывается
    в момент изменения, новый открывается с него. unit_id = None — прицеп не сопоставлен с трекером
    PFT: текущий период закрывается, новых показаний к рейсу не привязываем.
    Для первого снимка changed_at — плановое начало рейса (DATE_N), чтобы показания с начала рейса
    привязались, даже если статус в TMS сменили позже (AGENTS 4, п. 20).
    """
    current = _open_period(periods)
    if current is not None and current.unit_id == unit_id:
        return periods
    closed = tuple(_closed(period, changed_at) for period in periods)
    if unit_id is None:
        return closed
    return (*closed, TripUnitPeriod(unit_id=unit_id, valid_from=changed_at, valid_to=None))


def close_unit_periods(periods: tuple[TripUnitPeriod, ...], closed_at: datetime) -> tuple[TripUnitPeriod, ...]:
    """Закрывает открытый период при закрытии рейса (trip.closed) или отмене всех заказов."""
    return tuple(_closed(period, closed_at) for period in periods)


def is_waiting_for_unit(trip: Trip) -> bool:
    """Открытый рейс, у прицепа которого сейчас нет трекера PFT: показания к нему не привязываются."""
    return trip.status == TRIP_OPEN and trip.tms_trailer_id is not None and _open_period(trip.unit_periods) is None


def attach_found_unit(trip: Trip, unit_id: str) -> Trip:
    """Рейс с трекером, который нашёлся позже снимка (трекер появился в реестре PFT или в сопоставлении).

    Период открывается с конца последнего закрытого периода, а если их не было — с планового начала рейса:
    так к рейсу привяжутся и показания, пришедшие, пока трекер не был известен (AGENTS 4, п. 20).
    """
    starts_at = max((period.valid_to for period in trip.unit_periods if period.valid_to), default=trip.planned_start)
    return replace(trip, unit_periods=(*trip.unit_periods, TripUnitPeriod(unit_id, starts_at, None)))


def _open_period(periods: tuple[TripUnitPeriod, ...]) -> TripUnitPeriod | None:
    for period in periods:
        if period.valid_to is None:
            return period
    return None


def _closed(period: TripUnitPeriod, closed_at: datetime) -> TripUnitPeriod:
    if period.valid_to is not None:
        return period
    # Период не может закончиться раньше, чем начался (ограничение БД ck_trip_unit_periods_range).
    return replace(period, valid_to=max(closed_at, period.valid_from + _ONE_MICROSECOND))
