"""Гигиена заказа: каких обязательных полей не хватает (D-14, D-18).

Без режима, диапазона, дат и координат контроль груза молча не работает, поэтому пробелы видит менеджер.
Проверка одна и та же для заказа, который ждёт рейса, и для задания открытого рейса.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from alert_hub.domain.alerts.technical_types import TECH_TRIP_DATES, TECH_TRIP_POINT, TECH_TRIP_TEMP
from alert_hub.domain.models.enums import GeofenceKind, ReeferMode
from alert_hub.domain.models.trip import TRIP_OPEN, Trip, temperature_set
from alert_hub.domain.models.trip_event import LegSnapshot, PointSnapshot, TripSnapshot


@dataclass(frozen=True, slots=True)
class OrderUnderCheck:
    """Поля заказа и нужно ли их ещё проверять. active = False — заказ выполнен, отменён или рейс закрыт."""

    source: LegSnapshot
    active: bool
    temperature_missing: bool


@dataclass(frozen=True, slots=True)
class PointGap:
    """Точка без координат. key — номер точки TMS или заказ, если точка в нём не выбрана вовсе."""

    key: str
    kind: GeofenceKind
    tms_order_id: str


@dataclass(frozen=True, slots=True)
class OrderGaps:
    """Чего не хватает и какие просьбы пора закрыть (settled_*).

    Просьба по точке TMS живёт, пока у точки нет координат, даже если рейс закрыт: точка нужна следующим рейсам.
    Просьба «выберите точку» относится к одному заказу и уходит вместе с ним.
    """

    temperature: tuple[str, ...]
    settled_temperature: tuple[str, ...]
    dates: tuple[str, ...]
    settled_dates: tuple[str, ...]
    points: tuple[PointGap, ...]
    settled_points: tuple[str, ...]


def trip_orders(trip: Trip, snapshot: TripSnapshot) -> tuple[OrderUnderCheck, ...]:
    """Заказы рейса. Рейсу без прицепа температура не нужна: контролировать нечего (D-13)."""
    legs = {leg.tms_leg_id: leg for leg in trip.legs if leg.is_active} if trip.status == TRIP_OPEN else {}
    return tuple(
        OrderUnderCheck(
            source,
            active=source.tms_leg_id in legs,
            temperature_missing=trip.tms_trailer_id is not None
            and source.tms_leg_id in legs
            and legs[source.tms_leg_id].temperature_missing,
        )
        for source in snapshot.legs
    )


def waiting_order(source: LegSnapshot, mode_codes: Mapping[int, ReeferMode]) -> OrderUnderCheck:
    """Заказ, который ещё не в рейсе: прицеп неизвестен, поэтому температура нужна всегда, кроме режима none."""
    mode = None if source.reefer_mode_code is None else mode_codes.get(source.reefer_mode_code)
    return OrderUnderCheck(source, True, source.is_reefer and not temperature_set(mode, source.criteria))


def find_order_gaps(orders: Sequence[OrderUnderCheck], checked_from: Mapping[str, datetime]) -> OrderGaps:
    """Проверяет заказы. checked_from — «тип проверки → с какой даты создания заказа она действует»."""

    def in_scope(type_code: str) -> list[OrderUnderCheck]:
        since = checked_from.get(type_code)
        return [order for order in orders if order.active and _is_checked(order.source, since)]

    temperature = _order_ids(order for order in in_scope(TECH_TRIP_TEMP) if order.temperature_missing)
    dates = _order_ids(order for order in in_scope(TECH_TRIP_DATES) if order.source.dates_missing)
    points = tuple(gap for order in in_scope(TECH_TRIP_POINT) for gap in _point_gaps(order.source))
    known = _order_ids(orders)
    open_keys = {gap.key for gap in points}
    return OrderGaps(
        temperature=temperature,
        settled_temperature=tuple(order_id for order_id in known if order_id not in temperature),
        dates=dates,
        settled_dates=tuple(order_id for order_id in known if order_id not in dates),
        points=points,
        settled_points=tuple(key for key in _settled_points(orders) if key not in open_keys),
    )


def unselected_point_keys(tms_order_id: str) -> tuple[str, ...]:
    """Ключи просьб «выберите точку» одного заказа."""
    return tuple(f"{tms_order_id}:{kind.value}" for kind in GeofenceKind)


def _order_ids(orders: Iterable[OrderUnderCheck]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(order.source.tms_order_id for order in orders))


def _points(leg: LegSnapshot) -> tuple[tuple[GeofenceKind, str, PointSnapshot | None], ...]:
    # Не выбранная в заказе точка получает ключ по заказу: номера точки у неё нет.
    points = ((GeofenceKind.LOADING, leg.loading_point), (GeofenceKind.UNLOADING, leg.unloading_point))
    return tuple((kind, point.tms_point_id if point else _unselected_key(leg, kind), point) for kind, point in points)


def _unselected_key(leg: LegSnapshot, kind: GeofenceKind) -> str:
    return f"{leg.tms_order_id}:{kind.value}"


def _is_checked(leg: LegSnapshot, since: datetime | None) -> bool:
    return since is None or leg.order_created_at is None or leg.order_created_at >= since


def _point_gaps(leg: LegSnapshot) -> list[PointGap]:
    return [PointGap(key, kind, leg.tms_order_id) for kind, key, point in _points(leg) if not _is_filled(point)]


def _settled_points(orders: Sequence[OrderUnderCheck]) -> tuple[str, ...]:
    keys: list[str] = []
    for order in orders:
        for kind, key, point in _points(order.source):
            if _is_filled(point):
                keys.append(key)
            if point is not None or not order.active:
                keys.append(_unselected_key(order.source, kind))
    return tuple(dict.fromkeys(keys))


def _is_filled(point: PointSnapshot | None) -> bool:
    return point is not None and None not in (point.lat, point.lon, point.radius_m)
