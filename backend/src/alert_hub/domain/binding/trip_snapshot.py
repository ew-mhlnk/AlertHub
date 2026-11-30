"""Снимок рейса из события TmsBridge → рейс Alert Hub (ТЗ 5.6, 5.7; AGENTS 4, пп. 4, 8, 13).

Ход заданий (въезд в зону выгрузки, выезд, отмена) ведёт Alert Hub, поэтому при новом снимке
он переносится из уже сохранённого рейса по номеру задания TMS.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import uuid4

from alert_hub.domain.binding.geo import circle_polygon
from alert_hub.domain.binding.unit_periods import close_unit_periods, next_unit_periods
from alert_hub.domain.models.enums import GeofenceKind, RecipientRole, ReeferMode
from alert_hub.domain.models.trip import (
    LEG_PENDING,
    TRIP_CLOSED,
    TRIP_OPEN,
    Geofence,
    GeoPoint,
    Trip,
    TripLeg,
    TripUnitPeriod,
)
from alert_hub.domain.models.trip_event import LegSnapshot, PointSnapshot, TripEvent, TripEventKind, TripSnapshot

GEOFENCE_POLYGON_VERTICES = 32
"""Вершин в полигоне круга геозоны: хватает для карты, проверка попадания всё равно идёт по кругу."""


class SnapshotMissingError(Exception):
    """Событие trip.* пришло без снимка рейса (контракт это запрещает)."""


@dataclass(frozen=True, slots=True)
class TripSnapshotInput:
    """Событие, уже сохранённый рейс, трекер прицепа и перевод кодов REGIMHOU из справочника."""

    event: TripEvent
    existing: Trip | None
    unit_id: str | None
    mode_codes: Mapping[int, ReeferMode]


def build_trip(data: TripSnapshotInput) -> Trip:
    """Рейс после события. Первый снимок открывает период трекера с планового начала (DATE_N)."""
    event = data.event
    snapshot = event.snapshot
    if snapshot is None:
        raise SnapshotMissingError(f"Событие {event.kind} рейса {event.tms_trip_id} без снимка")
    existing = data.existing
    status = TRIP_CLOSED if event.kind is TripEventKind.CLOSED else TRIP_OPEN
    known_legs = {leg.tms_leg_id: leg for leg in existing.legs} if existing else {}
    return Trip(
        id=existing.id if existing else uuid4(),
        tms_trip_id=event.tms_trip_id,
        status=status,
        planned_start=snapshot.planned_start,
        planned_end=snapshot.planned_end,
        closed_at=snapshot.closed_at,
        snapshot_version=event.snapshot_version,
        legs=tuple(_leg(leg, known_legs.get(leg.tms_leg_id), data.mode_codes) for leg in snapshot.legs),
        responsibles=existing.responsibles if existing else (),
        unit_periods=_unit_periods(data, snapshot),
        tms_trailer_id=snapshot.tms_trailer_id,
        trailer_plate=snapshot.trailer_plate,
        tms_tractor_id=snapshot.tms_tractor_id,
        tms_driver_id=_driver_id(snapshot),
    )


def _unit_periods(data: TripSnapshotInput, snapshot: TripSnapshot) -> tuple[TripUnitPeriod, ...]:
    existing = data.existing
    if existing is not None and existing.status == TRIP_CLOSED:
        return existing.unit_periods  # Рейс уже закрыт: повторный снимок периоды не открывает.
    changed_at = snapshot.planned_start if existing is None else data.event.occurred_at
    periods = next_unit_periods(existing.unit_periods if existing else (), data.unit_id, changed_at)
    if data.event.kind is TripEventKind.CLOSED:
        periods = close_unit_periods(periods, snapshot.closed_at or data.event.occurred_at)
    return periods


def _leg(snapshot: LegSnapshot, known: TripLeg | None, mode_codes: Mapping[int, ReeferMode]) -> TripLeg:
    mode = None if snapshot.reefer_mode_code is None else mode_codes.get(snapshot.reefer_mode_code)
    geofences = tuple(
        _geofence(kind, point)
        for kind, point in (
            (GeofenceKind.LOADING, snapshot.loading_point),
            (GeofenceKind.UNLOADING, snapshot.unloading_point),
        )
        if point is not None
    )
    return TripLeg(
        id=known.id if known else uuid4(),
        tms_leg_id=snapshot.tms_leg_id,
        tms_order_id=snapshot.tms_order_id,
        sequence=snapshot.sequence,
        status=known.status if known else LEG_PENDING,
        is_reefer=snapshot.is_reefer,
        reefer_mode=mode,
        criteria=snapshot.criteria,
        geofences=geofences,
        unloading_entered_at=known.unloading_entered_at if known else None,
        completed_at=known.completed_at if known else None,
    )


def _geofence(kind: GeofenceKind, point: PointSnapshot) -> Geofence:
    center = GeoPoint(lat=point.lat, lon=point.lon)
    return Geofence(
        kind=kind,
        center=center,
        radius_m=point.radius_m,
        polygon=circle_polygon(center, point.radius_m, GEOFENCE_POLYGON_VERTICES),
        tms_point_id=point.tms_point_id,
    )


def rules_inputs_changed(before: Trip, after: Trip) -> bool:
    """Изменились ли прицеп, критерии, режим или геозоны: тогда правила рейса прогоняются заново (п. 20)."""
    if before.unit_periods != after.unit_periods:
        return True
    return _rule_inputs(before) != _rule_inputs(after)


def _rule_inputs(trip: Trip) -> tuple[tuple[object, ...], ...]:
    return tuple(
        (leg.tms_leg_id, leg.sequence, leg.is_reefer, leg.reefer_mode, leg.criteria, leg.geofences) for leg in trip.legs
    )


def _driver_id(snapshot: TripSnapshot) -> str | None:
    # Водитель для проверки документов (ТЗ 5.8): TSOTR.ID из снимка, даже если у него нет табельного номера.
    for employee in snapshot.employees:
        if employee.role is RecipientRole.DRIVER:
            return employee.tms_employee_id
    return None
