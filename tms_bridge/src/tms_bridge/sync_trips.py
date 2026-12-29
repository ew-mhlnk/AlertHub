"""Сверка рейсов: прочитать TMS, сравнить с отправленным, отправить разницу (ТЗ 5.7, 5.10; D-11, D-12)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

import structlog

from tms_bridge.events import CurrentTrip, PublishedTrip, TripChange, cancellation_of, change_of
from tms_bridge.ports import EventPublisher, PublishedTrips, TmsSource, TripsRead
from tms_bridge.snapshot import build_snapshot
from tms_bridge.tms_rows import TmsTrip, TripState

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SyncRules:
    """Пояс, в котором TMS хранит даты, и сколько дней назад мог начаться рейс, который ещё берём под контроль."""

    zone: tzinfo
    trip_max_age_days: int


MASS_CANCEL_MIN = 5
"""До стольких отмен за один проход — обычная работа."""


class SyncTrips:
    """Отправляет изменения рейсов. Состояние пишется после подтверждения брокера.

    Сбой между отправкой и записью даёт повтор события, а не потерю: Alert Hub повторы отбрасывает.
    """

    def __init__(
        self, source: TmsSource, publisher: EventPublisher, published: PublishedTrips, rules: SyncRules
    ) -> None:
        self._source = source
        self._publisher = publisher
        self._published = published
        self._rules = rules

    async def sync_changed(self, trip_ids: Iterable[str]) -> int:
        """Сверяет рейсы, которые изменились по аудиту. Возвращает число отправленных событий."""
        ids = frozenset(trip_ids)
        return await self._sync(ids, await self._source.trips_by_ids(ids)) if ids else 0

    async def sync_all(self, skip: Iterable[str] = ()) -> int:
        """Сверяет все открытые рейсы TMS и все, что считает открытыми Alert Hub. skip — рейсы, которые ещё правят."""
        skipped = frozenset(skip)
        fresh = await self._source.open_trips(self._rules.trip_max_age_days)
        found = frozenset(trip.trip_id for trip in fresh.trips)
        sent = await self._sync(found - skipped, fresh)
        # Остальные закрыты, отменены, удалены или просто старше срока: их состояние читаем по номеру.
        missing = await self._published.open_trip_ids() - found - skipped
        return sent + await self.sync_changed(missing)

    async def _sync(self, trip_ids: frozenset[str], read: TripsRead) -> int:
        previous = await self._published.get(trip_ids)
        employees = await self._source.employees({person for trip in read.trips for person in trip.employee_ids})
        changes: list[TripChange] = []
        seen: set[str] = set()
        for trip in read.trips:
            seen.add(trip.trip_id)
            known = previous.get(trip.trip_id)
            if trip.trip_id not in trip_ids or (known is None and self._is_forgotten(trip)):
                continue
            zone = self._rules.zone
            change = change_of(known, CurrentTrip(trip, build_snapshot(trip, employees, zone), zone))
            if change is not None:
                changes.append(change)
        changes += _deleted(previous, seen, read.read_at)
        return await self._send(await self._without_mass_cancellation(changes))

    def _is_forgotten(self, trip: TmsTrip) -> bool:
        # В TMS есть рейсы, которые открыли годы назад и не закрыли. Правка такого рейса контроль не включает.
        started_at = trip.header["DATE_START"].replace(tzinfo=self._rules.zone)
        return bool(trip.read_at - started_at > timedelta(days=self._rules.trip_max_age_days))

    async def _without_mass_cancellation(self, changes: list[TripChange]) -> list[TripChange]:
        # Разом пропала половина открытых рейсов — похоже на сбой view или прав, а не на работу людей.
        # Контроль с таких рейсов не снимаем, остальные события отправляем (разбор — в runbook).
        kept = [change for change in changes if change.published.state is not TripState.CANCELLED]
        cancelled = len(changes) - len(kept)
        if cancelled <= MASS_CANCEL_MIN:
            return changes
        known = len(await self._published.open_trip_ids())
        if cancelled * 2 <= known:
            return changes
        logger.error("mass_cancellation_blocked", cancelled=cancelled, open_trips=known)
        return kept

    async def _send(self, changes: list[TripChange]) -> int:
        sent = 0
        for change in changes:
            for event in change.events:
                await self._publisher.publish(event)
                sent += 1
                logger.info("trip_event_published", trip_event=event.routing_key, tms_trip_id=change.published.trip_id)
            await self._published.save(change.published)
        return sent


def _deleted(previous: Mapping[str, PublishedTrip], seen: set[str], read_at: datetime) -> list[TripChange]:
    return [
        cancellation_of(trip, read_at)
        for trip_id, trip in previous.items()
        if trip_id not in seen and trip.state is TripState.OPEN
    ]
