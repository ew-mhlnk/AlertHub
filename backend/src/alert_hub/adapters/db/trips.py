"""PostgreSQL: рейсы для Binding и событий TMS (ТЗ 5.6, 5.7; AGENTS 4, пп. 4, 8)."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.trip_rows import load_trip
from alert_hub.adapters.db.trip_snapshot_writer import write_trip
from alert_hub.domain.binding.leg_progress import LegProgress
from alert_hub.domain.models.trip import Trip

_TRIP_COLUMNS = (
    "id, tms_trip_id, status, planned_start, planned_end, closed_at, snapshot_version, tms_trailer_id, trailer_plate, "
    "tms_tractor_id, tms_driver_id"
)
_BY_TMS_ID = text(f"SELECT {_TRIP_COLUMNS} FROM trips WHERE tms_trip_id = :tms_trip_id")
# Binding: рейс, на котором стоял трекер в момент recorded_at (перецепки, AGENTS 4, п. 4).
_FOR_UNIT_AT = text(
    f"SELECT {_TRIP_COLUMNS} FROM trips WHERE id = (SELECT trip_id FROM trip_unit_periods "
    "WHERE unit_id = :unit_id AND valid_from <= :at AND (valid_to IS NULL OR valid_to > :at) "
    "ORDER BY valid_from DESC LIMIT 1)"
)
_RELEASED_AT = text(
    "SELECT max(valid_to) AS released_at FROM trip_unit_periods WHERE unit_id = :unit_id AND valid_to <= :before"
)
# Рейс ждёт трекер: прицеп известен, а открытого периода нет (трекер ещё не в реестре PFT или не сопоставлен).
_WAITING_FOR_UNIT = text(
    f"SELECT {_TRIP_COLUMNS} FROM trips WHERE status = 'open' AND tms_trailer_id IS NOT NULL AND NOT EXISTS "
    "(SELECT 1 FROM trip_unit_periods WHERE trip_unit_periods.trip_id = trips.id AND valid_to IS NULL) "
    "ORDER BY planned_start LIMIT :limit"
)
_SAVE_PROGRESS = text(
    "UPDATE trip_legs SET unloading_entered_at = :unloading_entered_at, completed_at = :completed_at, "
    "status = CASE WHEN CAST(:completed_at AS timestamptz) IS NULL OR status = 'cancelled' THEN status "
    "ELSE 'completed' END WHERE id = :leg_id"
)


class SqlTrips:
    """Реализация TripRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find_by_tms_trip_id(self, tms_trip_id: str) -> Trip | None:
        """Рейс по номеру TMS или None."""
        row = (await self._connection.execute(_BY_TMS_ID, {"tms_trip_id": tms_trip_id})).first()
        return None if row is None else await load_trip(self._connection, row)

    async def find_for_unit_at(self, unit_id: str, recorded_at: datetime) -> Trip | None:
        """Рейс трекера в момент recorded_at или None."""
        row = (await self._connection.execute(_FOR_UNIT_AT, {"unit_id": unit_id, "at": recorded_at})).first()
        return None if row is None else await load_trip(self._connection, row)

    async def unit_released_at(self, unit_id: str, before: datetime) -> datetime | None:
        """Конец последнего закрытого периода трекера до before."""
        row = (await self._connection.execute(_RELEASED_AT, {"unit_id": unit_id, "before": before})).first()
        return None if row is None else row.released_at

    async def save_snapshot(self, trip: Trip) -> None:
        """Сохраняет рейс целиком."""
        await write_trip(self._connection, trip)

    async def list_waiting_for_unit(self, limit: int) -> Sequence[Trip]:
        """Открытые рейсы без трекера с известным прицепом."""
        rows = (await self._connection.execute(_WAITING_FOR_UNIT, {"limit": limit})).all()
        return [await load_trip(self._connection, row) for row in rows]

    async def save_leg_progress(self, progress: LegProgress) -> None:
        """Въезд в зону выгрузки или завершение задания."""
        await self._connection.execute(
            _SAVE_PROGRESS,
            {
                "leg_id": progress.leg_id,
                "unloading_entered_at": progress.unloading_entered_at,
                "completed_at": progress.completed_at,
            },
        )
