"""PostgreSQL: снимок для проверки молчания — трекеры с рейсом и обслуживанием, LastSeen, пороги (FR-8…FR-10, FR-16).

Каждая таблица читается одним запросом на все трекеры: проверка 5 000 трекеров раз в минуту не превращается
в тысячи запросов (NFR-3).
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.alerts import SqlAlerts
from alert_hub.domain.liveness.snapshot import UnitWatch
from alert_hub.domain.liveness.thresholds import SilenceSubject, SilenceThreshold, TripContext
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.models.unit import LastSeen

# Рейс трекера сейчас — открытый период trip_unit_periods открытого рейса (Binding, AGENTS 4, п. 4).
# Режим обслуживания с истёкшим сроком уже не действует, даже если задача снятия ещё не отработала (FR-16).
_UNITS = text(
    "SELECT units.unit_id, units.monitoring_since, "
    "(units.maintenance_mode AND (units.maintenance_until IS NULL OR units.maintenance_until > :now)) "
    "AS in_maintenance, current_trip.id AS trip_id, current_trip.tms_trip_id "
    "FROM units LEFT JOIN LATERAL (SELECT trips.id, trips.tms_trip_id FROM trip_unit_periods AS periods "
    "JOIN trips ON trips.id = periods.trip_id WHERE periods.unit_id = units.unit_id AND trips.status = 'open' "
    "AND periods.valid_from <= :now AND (periods.valid_to IS NULL OR periods.valid_to > :now) "
    "ORDER BY periods.valid_from DESC LIMIT 1) AS current_trip ON true"
)
_LAST_SEEN = text("SELECT unit_id, sensor, last_recorded_at, last_received_at FROM last_seen")
_THRESHOLDS = text("SELECT subject, context, level, silence_sec, role FROM liveness_thresholds")


class SqlSilenceWatch:
    """Реализация SilenceWatchReader."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def units(self, now: datetime) -> Sequence[UnitWatch]:
        """Все трекеры реестра, включая те, что ни разу не присылали данных (ТЗ 9, этап 5)."""
        rows = await self._connection.execute(_UNITS, {"now": now})
        return [
            UnitWatch(
                unit_id=row.unit_id,
                monitoring_since=row.monitoring_since,
                in_maintenance=bool(row.in_maintenance),
                trip_id=row.trip_id,
                tms_trip_id=row.tms_trip_id,
            )
            for row in rows
        ]

    async def last_seen(self) -> Sequence[LastSeen]:
        """LastSeen из PostgreSQL."""
        rows = await self._connection.execute(_LAST_SEEN)
        return [LastSeen(row.unit_id, row.sensor, row.last_recorded_at, row.last_received_at) for row in rows]

    async def latest_alerts(self, type_codes: Sequence[str], since: datetime) -> Sequence[Alert]:
        """Последний алерт каждого типа по трекеру и датчику."""
        return await SqlAlerts(self._connection).latest_per_unit(type_codes, since)

    async def thresholds(self) -> Sequence[SilenceThreshold]:
        """Справочник порогов молчания."""
        rows = await self._connection.execute(_THRESHOLDS)
        return [
            SilenceThreshold(
                subject=SilenceSubject(row.subject),
                context=TripContext(row.context),
                level=row.level,
                silence=timedelta(seconds=row.silence_sec),
                role=RecipientRole(row.role),
            )
            for row in rows
        ]
