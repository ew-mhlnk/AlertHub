"""Гигиена заказа: каких обязательных полей не хватает в заказах рейса (D-14).

Без режима, диапазона, дат и координат контроль груза молча не работает, поэтому пробелы видит менеджер.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from alert_hub.domain.alerts.technical_types import TECH_TRIP_DATES, TECH_TRIP_POINT, TECH_TRIP_TEMP
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.trip import TRIP_OPEN, Trip, TripLeg
from alert_hub.domain.models.trip_event import LegSnapshot, PointSnapshot, TripSnapshot


@dataclass(frozen=True, slots=True)
class PointGap:
    """Точка без координат. key — номер точки TMS или задание, если точка в заказе не выбрана вовсе."""

    key: str
    kind: GeofenceKind
    tms_order_id: str


@dataclass(frozen=True, slots=True)
class OrderGaps:
    """Чего не хватает. settled_points — точки, просьбы по которым пора закрыть.

    Просьба по точке TMS живёт, пока у точки нет координат, даже если рейс закрыт: точка нужна следующим рейсам.
    Просьба «выберите точку» относится к одному заданию и уходит вместе с ним.
    """

    temperature: tuple[str, ...] = ()
    dates: tuple[str, ...] = ()
    points: tuple[PointGap, ...] = ()
    settled_points: tuple[str, ...] = ()


def find_order_gaps(trip: Trip, snapshot: TripSnapshot, checked_from: Mapping[str, datetime]) -> OrderGaps:
    """Проверяет заказы в работе. checked_from — «тип проверки → с какой даты создания заказа она действует»."""
    if trip.status != TRIP_OPEN:
        return OrderGaps(settled_points=_settled_points(snapshot, frozenset()))
    legs = {leg.tms_leg_id: leg for leg in trip.legs if leg.is_active}
    active = [(legs[source.tms_leg_id], source) for source in snapshot.legs if source.tms_leg_id in legs]

    def in_scope(type_code: str) -> list[tuple[TripLeg, LegSnapshot]]:
        return [(leg, source) for leg, source in active if _is_checked(source, checked_from.get(type_code))]

    # Рейсу без прицепа температура не нужна: контролировать нечего (D-13).
    temperature_legs = in_scope(TECH_TRIP_TEMP) if trip.tms_trailer_id is not None else []
    return OrderGaps(
        temperature=tuple(leg.tms_order_id for leg, _ in temperature_legs if leg.temperature_missing),
        dates=tuple(source.tms_order_id for _, source in in_scope(TECH_TRIP_DATES) if source.dates_missing),
        points=tuple(gap for _, source in in_scope(TECH_TRIP_POINT) for gap in _point_gaps(source)),
        settled_points=_settled_points(snapshot, frozenset(legs)),
    )


def point_keys(leg: LegSnapshot) -> tuple[tuple[GeofenceKind, str, PointSnapshot | None], ...]:
    """Точки задания с их ключами. Не выбранная в заказе точка получает ключ по заданию."""
    points = ((GeofenceKind.LOADING, leg.loading_point), (GeofenceKind.UNLOADING, leg.unloading_point))
    return tuple((kind, point.tms_point_id if point else _unselected_key(leg, kind), point) for kind, point in points)


def _unselected_key(leg: LegSnapshot, kind: GeofenceKind) -> str:
    return f"{leg.tms_leg_id}:{kind.value}"


def _is_checked(leg: LegSnapshot, since: datetime | None) -> bool:
    return since is None or leg.order_created_at is None or leg.order_created_at >= since


def _point_gaps(leg: LegSnapshot) -> list[PointGap]:
    return [PointGap(key, kind, leg.tms_order_id) for kind, key, point in point_keys(leg) if not _is_filled(point)]


def _settled_points(snapshot: TripSnapshot, active_leg_ids: frozenset[str]) -> tuple[str, ...]:
    keys: list[str] = []
    for leg in snapshot.legs:
        for kind, key, point in point_keys(leg):
            if _is_filled(point):
                keys.append(key)
            if point is not None or leg.tms_leg_id not in active_leg_ids:
                keys.append(_unselected_key(leg, kind))
    return tuple(dict.fromkeys(keys))


def _is_filled(point: PointSnapshot | None) -> bool:
    return point is not None and None not in (point.lat, point.lon, point.radius_m)
