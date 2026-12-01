"""Подделки портов правил и алертов: показания, рейсы, алерты, журнал, доказательства — в памяти (этап 2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from uuid import UUID

from alert_hub.application.ports.alerts import AlertConcurrencyError
from alert_hub.application.ports.rules_store import ReadingWindow, RulesParameters
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES
from alert_hub.domain.binding.leg_progress import LegProgress
from alert_hub.domain.binding.trip_binding import period_at
from alert_hub.domain.binding.unit_periods import is_waiting_for_unit
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import ReeferMode
from alert_hub.domain.models.reading import Reading
from alert_hub.domain.models.trip import Trip
from helpers.rules_builders import default_alert_types

RULES_PARAMETERS = RulesParameters(
    lookback=timedelta(hours=6),
    reefer_mode_codes={2: ReeferMode.AUTO, 3: ReeferMode.CONTINUOUS},
    rerun_lookback=timedelta(days=1),
)


class FixedRulesParameters:
    """Параметры правил по умолчанию (как в миграции 0009)."""

    async def load(self) -> RulesParameters:
        return RULES_PARAMETERS


@dataclass
class InMemoryRules:
    """Общее «хранилище» правил и алертов для всех транзакций теста."""

    readings: list[Reading] = field(default_factory=list)
    trips: dict[str, Trip] = field(default_factory=dict)
    alerts: list[Alert] = field(default_factory=list)
    timeline: list[TimelineEntry] = field(default_factory=list)
    evidence: list[tuple[UUID, Reading]] = field(default_factory=list)
    alert_types: dict[str, AlertType] = field(default_factory=default_alert_types)
    trailer_units: dict[str, str] = field(default_factory=dict)

    def events_of(self, alert: Alert) -> list[str]:
        """Имена событий журнала алерта по порядку."""
        return [entry.event for entry in self.timeline if entry.alert_id == alert.id]

    def alerts_of(self, type_code: str) -> list[Alert]:
        """Алерты типа в порядке создания."""
        return [alert for alert in self.alerts if alert.type_code == type_code]


class FakeReadings:
    """ReadingRepository в памяти."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def add_all(self, readings: Sequence[Reading]) -> None:
        self.store.readings.extend(readings)

    async def window(self, query: ReadingWindow) -> Sequence[Reading]:
        selected = [
            reading
            for reading in self.store.readings
            if reading.unit_id == query.unit_id
            and reading.signal in query.signals
            and reading.recorded_at >= query.since
            and (query.until is None or reading.recorded_at < query.until)
        ]
        return sorted(selected, key=lambda reading: reading.recorded_at)

    async def latest_recorded_at(self, unit_id: str, since: datetime, until: datetime | None) -> datetime | None:
        times = [
            reading.recorded_at
            for reading in self.store.readings
            if reading.unit_id == unit_id
            and reading.recorded_at >= since
            and (until is None or reading.recorded_at < until)
        ]
        return max(times, default=None)


class FakeTrips:
    """TripRepository в памяти."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def find_by_tms_trip_id(self, tms_trip_id: str) -> Trip | None:
        return self.store.trips.get(tms_trip_id)

    async def find_for_unit_at(self, unit_id: str, recorded_at: datetime) -> Trip | None:
        for trip in self.store.trips.values():
            if period_at(trip.unit_periods, unit_id, recorded_at) is not None:
                return trip
        return None

    async def unit_released_at(self, unit_id: str, before: datetime) -> datetime | None:
        ends = [
            period.valid_to
            for trip in self.store.trips.values()
            for period in trip.unit_periods
            if period.unit_id == unit_id and period.valid_to is not None and period.valid_to <= before
        ]
        return max(ends, default=None)

    async def save_snapshot(self, trip: Trip) -> None:
        self.store.trips[trip.tms_trip_id] = trip

    async def list_waiting_for_unit(self, limit: int) -> Sequence[Trip]:
        waiting = [trip for trip in self.store.trips.values() if is_waiting_for_unit(trip)]
        return sorted(waiting, key=lambda trip: trip.planned_start)[:limit]

    async def save_leg_progress(self, progress: LegProgress) -> None:
        for tms_trip_id, trip in self.store.trips.items():
            legs = tuple(
                replace(leg, unloading_entered_at=progress.unloading_entered_at, completed_at=progress.completed_at)
                if leg.id == progress.leg_id
                else leg
                for leg in trip.legs
            )
            self.store.trips[tms_trip_id] = replace(trip, legs=legs)


class FakeAlerts:
    """AlertRepository в памяти с проверкой «один открытый на ключ» и version, как в БД."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def get(self, alert_id: UUID) -> Alert | None:
        found = next((alert for alert in self.store.alerts if alert.id == alert_id), None)
        return None if found is None else replace(found)

    async def lock(self, alert_id: UUID) -> Alert | None:
        return await self.get(alert_id)

    async def find_open_by_dedup_key(self, dedup_key: str) -> Alert | None:
        return next((alert for alert in self._open() if alert.dedup_key == dedup_key), None)

    async def find_latest_by_dedup_key(self, dedup_key: str) -> Alert | None:
        same_key = [alert for alert in self.store.alerts if alert.dedup_key == dedup_key]
        return max(same_key, key=lambda alert: alert.triggered_at, default=None)

    async def list_open_by_trip(self, trip_id: UUID) -> Sequence[Alert]:
        return [alert for alert in self._open() if alert.trip_id == trip_id]

    async def add(self, alert: Alert) -> None:
        if await self.find_open_by_dedup_key(alert.dedup_key) is not None:
            raise AssertionError(f"Второй открытый алерт с ключом {alert.dedup_key}")
        self.store.alerts.append(replace(alert))

    async def save(self, alert: Alert) -> Alert:
        index = next(i for i, stored in enumerate(self.store.alerts) if stored.id == alert.id)
        if self.store.alerts[index].version != alert.version:
            raise AlertConcurrencyError(str(alert.id))
        saved = replace(alert, version=alert.version + 1)
        self.store.alerts[index] = saved
        return replace(saved)

    def _open(self) -> list[Alert]:
        return [alert for alert in self.store.alerts if alert.status not in CLOSED_ALERT_STATUSES]


class FakeTimeline:
    """TimelineWriter в памяти."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def append(self, entry: TimelineEntry) -> None:
        self.store.timeline.append(entry)


class FakeEvidence:
    """EvidenceWriter в памяти."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def append(self, alert_id: UUID, readings: Sequence[Reading]) -> None:
        self.store.evidence.extend((alert_id, reading) for reading in readings)


class FakeAlertTypes:
    """AlertTypeCatalog в памяти: ревизия справочника всегда 7."""

    def __init__(self, store: InMemoryRules) -> None:
        self.store = store

    async def load_active(self) -> Mapping[str, AlertType]:
        return dict(self.store.alert_types)

    async def get(self, code: str) -> AlertType | None:
        return self.store.alert_types.get(code)

    async def revision(self) -> int:
        return 7
