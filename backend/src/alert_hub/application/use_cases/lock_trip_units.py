"""Блокировка трекеров рейса до изменений рейса и алертов (NFR-4; AGENTS 9.2).

Приём телеметрии сначала блокирует трекер, потом трогает задания рейса. Событие рейса блокирует
трекеры в том же порядке (до записи рейса и по возрастанию unit_id), поэтому взаимных блокировок нет.
"""

from collections.abc import Iterable

from alert_hub.application.ports.trips import UnitRepository
from alert_hub.domain.models.trip import Trip


async def lock_trip_units(units: UnitRepository, trip: Trip | None, extra_unit_id: str | None) -> None:
    """Блокирует трекеры всех периодов рейса и трекер нового прицепа."""
    for unit_id in sorted(_unit_ids(trip, extra_unit_id)):
        await units.lock(unit_id)


def _unit_ids(trip: Trip | None, extra_unit_id: str | None) -> Iterable[str]:
    unit_ids = {period.unit_id for period in trip.unit_periods} if trip is not None else set()
    if extra_unit_id is not None:
        unit_ids.add(extra_unit_id)
    return unit_ids
