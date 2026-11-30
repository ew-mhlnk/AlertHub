"""Ход задания рейса по координатам трекера: въезд в зону выгрузки и выезд из неё (AGENTS 4, п. 8)."""

from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.trips import TripRepository
from alert_hub.domain.binding.leg_progress import leg_progress
from alert_hub.domain.binding.trip_binding import bind
from alert_hub.domain.models.trip import GeoPoint

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PositionFix:
    """Координаты трекера в момент recorded_at."""

    unit_id: str
    point: GeoPoint
    recorded_at: datetime


class TrackLegProgress:
    """Отмечает въезд и выезд. Выезд из зоны выгрузки завершает задание, активным становится следующее."""

    async def execute(self, trips: TripRepository, fix: PositionFix) -> None:
        """Сохраняет изменение хода задания, если оно есть."""
        trip = await trips.find_for_unit_at(fix.unit_id, fix.recorded_at)
        if trip is None:
            return
        binding = bind(trip, fix.unit_id, fix.recorded_at)
        if binding is None or binding.leg is None:
            return
        progress = leg_progress(binding.leg, fix.point, fix.recorded_at)
        if progress is None:
            return
        await trips.save_leg_progress(progress)
        logger.info("trip_leg_progress", tms_trip_id=trip.tms_trip_id, tms_leg_id=binding.leg.tms_leg_id,
                    completed=progress.completed_at is not None)  # fmt: skip
