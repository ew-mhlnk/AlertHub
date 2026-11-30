"""PostgreSQL: чтение рейса со всеми заданиями, критериями, геозонами и периодами трекеров (ТЗ 6.1; D-5)."""

from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.models.enums import GeofenceKind, ReeferMode
from alert_hub.domain.models.trip import Geofence, GeoPoint, Trip, TripCriteria, TripLeg, TripUnitPeriod

_LEGS = text(
    "SELECT id, tms_leg_id, tms_order_id, sequence, status, is_reefer, reefer_mode, unloading_entered_at, completed_at "
    "FROM trip_legs WHERE trip_id = :trip_id ORDER BY sequence"
)
_CRITERIA = text(
    "SELECT trip_leg_id, compartment, temp_min, temp_max, setpoint, setpoint_tolerance FROM trip_criteria "
    "WHERE trip_leg_id = ANY(:leg_ids) ORDER BY compartment"
)
_GEOFENCES = text(
    "SELECT trip_leg_id, kind, tms_point_id, center_lat, center_lon, radius_m, area FROM geofences "
    "WHERE trip_leg_id = ANY(:leg_ids) ORDER BY kind"
)
_PERIODS = text(
    "SELECT unit_id, valid_from, valid_to FROM trip_unit_periods WHERE trip_id = :trip_id ORDER BY valid_from"
)


async def load_trip(connection: AsyncConnection, trip_row: Row[Any]) -> Trip:
    """Собирает рейс по строке trips: явные запросы вместо ленивой загрузки (AGENTS 9.6)."""
    legs = await _load_legs(connection, trip_row.id)
    periods = (await connection.execute(_PERIODS, {"trip_id": trip_row.id})).all()
    return Trip(
        id=trip_row.id,
        tms_trip_id=trip_row.tms_trip_id,
        status=trip_row.status,
        planned_start=trip_row.planned_start,
        planned_end=trip_row.planned_end,
        closed_at=trip_row.closed_at,
        snapshot_version=trip_row.snapshot_version,
        legs=legs,
        responsibles=(),
        unit_periods=tuple(TripUnitPeriod(row.unit_id, row.valid_from, row.valid_to) for row in periods),
        tms_trailer_id=trip_row.tms_trailer_id,
        trailer_plate=trip_row.trailer_plate,
        tms_tractor_id=trip_row.tms_tractor_id,
        tms_driver_id=trip_row.tms_driver_id,
    )


async def _load_legs(connection: AsyncConnection, trip_id: UUID) -> tuple[TripLeg, ...]:
    leg_rows = (await connection.execute(_LEGS, {"trip_id": trip_id})).all()
    leg_ids = [row.id for row in leg_rows]
    criteria: dict[UUID, list[TripCriteria]] = {leg_id: [] for leg_id in leg_ids}
    for row in await connection.execute(_CRITERIA, {"leg_ids": leg_ids}):
        criteria[row.trip_leg_id].append(
            TripCriteria(row.compartment, row.temp_min, row.temp_max, row.setpoint, row.setpoint_tolerance)
        )
    geofences: dict[UUID, list[Geofence]] = {leg_id: [] for leg_id in leg_ids}
    for row in await connection.execute(_GEOFENCES, {"leg_ids": leg_ids}):
        geofences[row.trip_leg_id].append(_geofence(row))
    return tuple(_leg(row, tuple(criteria[row.id]), tuple(geofences[row.id])) for row in leg_rows)


def _leg(row: Row[Any], criteria: tuple[TripCriteria, ...], geofences: tuple[Geofence, ...]) -> TripLeg:
    return TripLeg(
        id=row.id,
        tms_leg_id=row.tms_leg_id,
        tms_order_id=row.tms_order_id,
        sequence=row.sequence,
        status=row.status,
        is_reefer=row.is_reefer,
        reefer_mode=ReeferMode(row.reefer_mode) if row.reefer_mode else None,
        criteria=criteria,
        geofences=geofences,
        unloading_entered_at=row.unloading_entered_at,
        completed_at=row.completed_at,
    )


def _geofence(row: Row[Any]) -> Geofence:
    ring = row.area["coordinates"][0]
    return Geofence(
        kind=GeofenceKind(row.kind),
        center=GeoPoint(lat=row.center_lat, lon=row.center_lon),
        radius_m=row.radius_m,
        polygon=tuple(GeoPoint(lat=lat, lon=lon) for lon, lat in ring[:-1]),
        tms_point_id=row.tms_point_id,
    )


def polygon_geojson(points: tuple[GeoPoint, ...]) -> dict[str, Any]:
    """Полигон GeoJSON: порядок координат [lon, lat], кольцо замкнуто."""
    ring = [[point.lon, point.lat] for point in points]
    if ring:
        ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}
