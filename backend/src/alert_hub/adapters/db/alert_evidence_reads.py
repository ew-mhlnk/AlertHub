"""PostgreSQL: доказательства алерта для графика и карты (ТЗ 6.2; AGENTS 4, пп. 16, 23).

Координаты в alert_evidence не копируются: они читаются из telemetry_readings по message_id показания.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.alert_types import SqlAlertTypes
from alert_hub.application.ports.alert_queries import EvidencePoint, EvidenceRecord, SitePoint
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.trip import GeoPoint

MAX_BUCKETS = 200
"""На сколько отрезков делится ряд датчика: от отрезка остаются минимум и максимум, поэтому пик не теряется."""

_POINTS = text(
    "WITH points AS (SELECT DISTINCT recorded_at, sensor, numeric_value FROM alert_evidence "
    "  WHERE alert_id = :alert_id AND numeric_value IS NOT NULL), "
    "bucketed AS (SELECT *, ntile(:buckets) OVER (PARTITION BY sensor ORDER BY recorded_at) AS bucket, "
    "  count(*) OVER () AS total, max(recorded_at) OVER () AS last_at FROM points), "
    "ranked AS (SELECT *, row_number() OVER (PARTITION BY sensor, bucket ORDER BY numeric_value, recorded_at) AS low, "
    "  row_number() OVER (PARTITION BY sensor, bucket ORDER BY numeric_value DESC, recorded_at) AS high FROM bucketed) "
    "SELECT recorded_at, sensor, numeric_value, total FROM ranked "
    "WHERE low = 1 OR high = 1 OR recorded_at IN (:triggered_at, last_at) ORDER BY recorded_at, sensor"
)
# Только показание момента срабатывания: место другого показания выдало бы чужую точку за место нарушения.
_POSITION = text(
    "SELECT r.lat, r.lon FROM alert_evidence e JOIN telemetry_readings r ON r.message_id = e.message_id "
    "WHERE e.alert_id = :alert_id AND e.recorded_at = :triggered_at AND r.lat IS NOT NULL AND r.lon IS NOT NULL LIMIT 1"
)
_SITES = text(
    "SELECT g.kind, g.center_lat, g.center_lon FROM geofences g JOIN trip_legs l ON l.id = g.trip_leg_id "
    "WHERE l.trip_id = :trip_id AND l.tms_leg_id = :tms_leg_id"
)


async def load_evidence(connection: AsyncConnection, alert: Alert) -> EvidenceRecord:
    """Показания, место и точки задания алерта."""
    values: dict[str, Any] = {"alert_id": alert.id, "triggered_at": alert.triggered_at}
    rows = (await connection.execute(_POINTS, {**values, "buckets": MAX_BUCKETS})).all()
    position = (await connection.execute(_POSITION, values)).first()
    alert_type = await SqlAlertTypes(connection).get(alert.type_code)
    return EvidenceRecord(
        alert=alert,
        points=tuple(EvidencePoint(row.recorded_at, row.sensor, float(row.numeric_value)) for row in rows),
        points_total=rows[0].total if rows else 0,
        position=None if position is None else GeoPoint(position.lat, position.lon),
        sites=await _sites(connection, alert.trip_id, alert.criteria_snapshot.tms_leg_id),
        setpoint_tolerance=0 if alert_type is None else alert_type.rule_settings.setpoint_tolerance,
    )


async def _sites(connection: AsyncConnection, trip_id: UUID | None, tms_leg_id: str | None) -> tuple[SitePoint, ...]:
    if trip_id is None or tms_leg_id is None:
        return ()
    rows = await connection.execute(_SITES, {"trip_id": trip_id, "tms_leg_id": tms_leg_id})
    return tuple(SitePoint(GeofenceKind(row.kind), GeoPoint(row.center_lat, row.center_lon)) for row in rows)
