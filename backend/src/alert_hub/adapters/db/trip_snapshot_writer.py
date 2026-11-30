"""PostgreSQL: запись снимка рейса. Ход задания (въезд/выезд) снимок TMS не перезаписывает (AGENTS 4, п. 8)."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.trip_rows import polygon_geojson
from alert_hub.domain.models.trip import Trip, TripLeg

_UPSERT_TRIP = text(
    "INSERT INTO trips (id, tms_trip_id, status, planned_start, planned_end, closed_at, snapshot_version, "
    "tms_trailer_id, trailer_plate, tms_tractor_id, tms_driver_id) VALUES (:id, :tms_trip_id, :status, :planned_start, "
    ":planned_end, :closed_at, :snapshot_version, :tms_trailer_id, :trailer_plate, :tms_tractor_id, :tms_driver_id) "
    "ON CONFLICT (id) DO UPDATE SET status = EXCLUDED.status, planned_start = EXCLUDED.planned_start, "
    "planned_end = EXCLUDED.planned_end, closed_at = EXCLUDED.closed_at, snapshot_version = EXCLUDED.snapshot_version, "
    "tms_trailer_id = EXCLUDED.tms_trailer_id, trailer_plate = EXCLUDED.trailer_plate, "
    "tms_tractor_id = EXCLUDED.tms_tractor_id, tms_driver_id = EXCLUDED.tms_driver_id, updated_at = now()"
)
_UPSERT_LEG = text(
    "INSERT INTO trip_legs (id, trip_id, tms_leg_id, tms_order_id, sequence, status, is_reefer, reefer_mode) "
    "VALUES (:id, :trip_id, :tms_leg_id, :tms_order_id, :sequence, :status, :is_reefer, :reefer_mode) "
    "ON CONFLICT (trip_id, tms_leg_id) DO UPDATE SET tms_order_id = EXCLUDED.tms_order_id, "
    "sequence = EXCLUDED.sequence, status = EXCLUDED.status, is_reefer = EXCLUDED.is_reefer, "
    "reefer_mode = EXCLUDED.reefer_mode"
)
_DELETE_MISSING_LEGS = text("DELETE FROM trip_legs WHERE trip_id = :trip_id AND NOT (id = ANY(:leg_ids))")
_DELETE_CRITERIA = text("DELETE FROM trip_criteria WHERE trip_leg_id = ANY(:leg_ids)")
_DELETE_GEOFENCES = text("DELETE FROM geofences WHERE trip_leg_id = ANY(:leg_ids)")
_INSERT_CRITERIA = text(
    "INSERT INTO trip_criteria (trip_leg_id, compartment, temp_min, temp_max, setpoint, setpoint_tolerance) "
    "VALUES (:leg_id, :compartment, :temp_min, :temp_max, :setpoint, :setpoint_tolerance)"
)
_INSERT_GEOFENCE = text(
    "INSERT INTO geofences (trip_leg_id, kind, tms_point_id, center_lat, center_lon, radius_m, area) "
    "VALUES (:leg_id, :kind, :tms_point_id, :center_lat, :center_lon, :radius_m, CAST(:area AS jsonb))"
)
_DELETE_PERIODS = text("DELETE FROM trip_unit_periods WHERE trip_id = :trip_id")
_INSERT_PERIOD = text(
    "INSERT INTO trip_unit_periods (trip_id, unit_id, valid_from, valid_to) "
    "VALUES (:trip_id, :unit_id, :valid_from, :valid_to)"
)


async def write_trip(connection: AsyncConnection, trip: Trip) -> None:
    """Сохраняет рейс целиком: строку рейса, задания, критерии, геозоны и периоды трекеров."""
    await connection.execute(
        _UPSERT_TRIP,
        {
            "id": trip.id,
            "tms_trip_id": trip.tms_trip_id,
            "status": trip.status,
            "planned_start": trip.planned_start,
            "planned_end": trip.planned_end,
            "closed_at": trip.closed_at,
            "snapshot_version": trip.snapshot_version,
            "tms_trailer_id": trip.tms_trailer_id,
            "trailer_plate": trip.trailer_plate,
            "tms_tractor_id": trip.tms_tractor_id,
            "tms_driver_id": trip.tms_driver_id,
        },
    )
    leg_ids = [leg.id for leg in trip.legs]
    await connection.execute(_DELETE_MISSING_LEGS, {"trip_id": trip.id, "leg_ids": leg_ids})
    for leg in trip.legs:
        await _write_leg(connection, trip.id, leg)
    await connection.execute(_DELETE_CRITERIA, {"leg_ids": leg_ids})
    await connection.execute(_DELETE_GEOFENCES, {"leg_ids": leg_ids})
    for leg in trip.legs:
        await _write_leg_children(connection, leg)
    await _write_periods(connection, trip)


async def _write_leg(connection: AsyncConnection, trip_id: UUID, leg: TripLeg) -> None:
    await connection.execute(
        _UPSERT_LEG,
        {
            "id": leg.id,
            "trip_id": trip_id,
            "tms_leg_id": leg.tms_leg_id,
            "tms_order_id": leg.tms_order_id,
            "sequence": leg.sequence,
            "status": leg.status,
            "is_reefer": leg.is_reefer,
            "reefer_mode": leg.reefer_mode.value if leg.reefer_mode else None,
        },
    )


async def _write_leg_children(connection: AsyncConnection, leg: TripLeg) -> None:
    for criteria in leg.criteria:
        await connection.execute(
            _INSERT_CRITERIA,
            {
                "leg_id": leg.id,
                "compartment": criteria.compartment,
                "temp_min": criteria.temp_min,
                "temp_max": criteria.temp_max,
                "setpoint": criteria.setpoint,
                "setpoint_tolerance": criteria.setpoint_tolerance,
            },
        )
    for geofence in leg.geofences:
        await connection.execute(
            _INSERT_GEOFENCE,
            {
                "leg_id": leg.id,
                "kind": geofence.kind.value,
                "tms_point_id": geofence.tms_point_id,
                "center_lat": geofence.center.lat,
                "center_lon": geofence.center.lon,
                "radius_m": geofence.radius_m,
                "area": json.dumps(polygon_geojson(geofence.polygon)),
            },
        )


async def _write_periods(connection: AsyncConnection, trip: Trip) -> None:
    await connection.execute(_DELETE_PERIODS, {"trip_id": trip.id})
    for period in trip.unit_periods:
        await connection.execute(
            _INSERT_PERIOD,
            {
                "trip_id": trip.id,
                "unit_id": period.unit_id,
                "valid_from": period.valid_from,
                "valid_to": period.valid_to,
            },
        )
