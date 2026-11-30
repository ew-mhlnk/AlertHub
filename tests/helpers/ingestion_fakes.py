"""Подделки портов приёма данных для модульных тестов: всё хранится в памяти одного InMemoryIngestion."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Self
from uuid import UUID, uuid4

from alert_hub.application.ports.parameters import IngestionParameters
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.ports.telemetry import DeadLetter
from alert_hub.domain.models.unit import LastSeen, Unit, UnitSequence
from helpers.notification_fakes import (
    FakeAssignments,
    FakeAudit,
    FakeDeliveries,
    FakeEmployees,
    FakeReactionLinks,
    FakeRecipients,
    FakeTemplates,
    InMemoryNotifications,
)
from helpers.rules_fakes import (
    FakeAlerts,
    FakeAlertTypes,
    FakeEvidence,
    FakeReadings,
    FakeTimeline,
    FakeTrips,
    InMemoryRules,
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

DEFAULT_PARAMETERS = IngestionParameters(
    clock_future_tolerance=timedelta(seconds=300),
    pft_history_limit=timedelta(days=7),
    seq_reset_tolerance=timedelta(seconds=300),
    units_state_interval=timedelta(minutes=5),
    units_registry_interval=timedelta(hours=1),
)


class FixedClock:
    """Часы, которые всегда показывают NOW."""

    def now(self) -> datetime:
        return NOW


class FixedParameters:
    """Параметры из DEFAULT_PARAMETERS."""

    async def load(self) -> IngestionParameters:
        return DEFAULT_PARAMETERS


@dataclass
class StoredJob:
    """Задача в памяти."""

    id: UUID
    job: NewJob
    status: str = "pending"
    attempt: int = 0
    error: str | None = None


@dataclass
class InMemoryIngestion:
    """Общее «хранилище» для всех транзакций теста."""

    processed: set[UUID] = field(default_factory=set)
    units: dict[str, Unit] = field(default_factory=dict)
    sequences: dict[str, UnitSequence] = field(default_factory=dict)
    jobs: list[StoredJob] = field(default_factory=list)
    dead_letters: list[DeadLetter] = field(default_factory=list)
    last_seen: list[LastSeen] = field(default_factory=list)
    tms_processed: set[UUID] = field(default_factory=set)
    rules: InMemoryRules = field(default_factory=InMemoryRules)
    notifications: InMemoryNotifications = field(default_factory=InMemoryNotifications)
    commits: int = 0

    def unit_of_work(self) -> "FakeUnitOfWork":
        return FakeUnitOfWork(self)

    def jobs_of(self, kind: JobKind) -> list[StoredJob]:
        return [stored for stored in self.jobs if stored.job.kind is kind]


class FakeUnitOfWork:
    """Реализация IngestionUnitOfWork поверх InMemoryIngestion; сама она же — все репозитории."""

    def __init__(self, store: InMemoryIngestion) -> None:
        self.store = store

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        return None

    async def commit(self) -> None:
        self.store.commits += 1

    @property
    def assignments(self) -> FakeAssignments:
        return FakeAssignments(self.store.notifications)

    @property
    def recipients(self) -> FakeRecipients:
        return FakeRecipients(self.store.notifications)

    @property
    def employees(self) -> FakeEmployees:
        return FakeEmployees(self.store.notifications)

    @property
    def trip_responsibles(self) -> FakeEmployees:
        return FakeEmployees(self.store.notifications)

    @property
    def deliveries(self) -> FakeDeliveries:
        return FakeDeliveries(self.store.notifications)

    @property
    def reaction_links(self) -> FakeReactionLinks:
        return FakeReactionLinks(self.store.notifications)

    @property
    def templates(self) -> FakeTemplates:
        return FakeTemplates(self.store.notifications)

    @property
    def audit(self) -> FakeAudit:
        return FakeAudit(self.store.notifications)

    @property
    def processed_messages(self) -> Self:
        return self

    @property
    def units(self) -> "FakeUnits":
        return FakeUnits(self.store)

    @property
    def jobs(self) -> "FakeJobs":
        return FakeJobs(self.store)

    @property
    def dead_letters(self) -> Self:
        return self

    @property
    def last_seen(self) -> Self:
        return self

    @property
    def tms_messages(self) -> "FakeTmsMessages":
        return FakeTmsMessages(self.store)

    @property
    def readings(self) -> FakeReadings:
        return FakeReadings(self.store.rules)

    @property
    def trips(self) -> FakeTrips:
        return FakeTrips(self.store.rules)

    @property
    def alerts(self) -> FakeAlerts:
        return FakeAlerts(self.store.rules)

    @property
    def timeline(self) -> FakeTimeline:
        return FakeTimeline(self.store.rules)

    @property
    def evidence(self) -> FakeEvidence:
        return FakeEvidence(self.store.rules)

    @property
    def alert_types(self) -> FakeAlertTypes:
        return FakeAlertTypes(self.store.rules)

    async def register(self, message_id: UUID, message_time: datetime) -> bool:
        if message_id in self.store.processed:
            return False
        self.store.processed.add(message_id)
        return True

    async def record(self, dead_letter: DeadLetter) -> None:
        self.store.dead_letters.append(dead_letter)

    async def save_newer(self, records: Sequence[LastSeen]) -> None:
        self.store.last_seen.extend(records)


class FakeTmsMessages:
    """Дедупликация событий TmsBridge в памяти."""

    def __init__(self, store: InMemoryIngestion) -> None:
        self.store = store

    async def register(self, message_id: UUID, message_time: datetime) -> bool:
        if message_id in self.store.tms_processed:
            return False
        self.store.tms_processed.add(message_id)
        return True


class FakeUnits:
    """UnitRepository в памяти."""

    def __init__(self, store: InMemoryIngestion) -> None:
        self.store = store

    async def get(self, unit_id: str) -> Unit | None:
        return self.store.units.get(unit_id)

    async def lock(self, unit_id: str) -> None:
        self.store.units.setdefault(unit_id, Unit(unit_id, None, None, False, None))

    async def get_sequence(self, unit_id: str) -> UnitSequence | None:
        return self.store.sequences.get(unit_id)

    async def save_sequence(self, sequence: UnitSequence) -> None:
        self.store.sequences[sequence.unit_id] = sequence

    async def find_by_trailer(self, tms_trailer_id: str, plate: str | None) -> str | None:
        """Как в БД: сначала явное сопоставление прицепа, затем госномер из реестра PFT."""
        explicit = self.store.rules.trailer_units.get(tms_trailer_id)
        if explicit is not None or plate is None:
            return explicit
        return next((unit.unit_id for unit in self.store.units.values() if unit.plate == plate), None)

    async def register(self, unit_id: str, plate: str | None) -> bool:
        is_new = unit_id not in self.store.units
        self.store.units[unit_id] = Unit(unit_id, plate, None, False, None)
        return is_new


class FakeJobs:
    """ScheduledJobQueue в памяти с проверкой dedup_key среди активных задач."""

    def __init__(self, store: InMemoryIngestion) -> None:
        self.store = store

    async def schedule(self, job: NewJob) -> bool:
        active = [s for s in self.store.jobs if s.status in ("pending", "running") and s.job.dedup_key is not None]
        if any(stored.job.dedup_key == job.dedup_key for stored in active):
            return False
        self.store.jobs.append(StoredJob(uuid4(), job))
        return True

    async def claim_due(
        self, kinds: Sequence[JobKind], limit: int, partition: Mapping[str, str] | None = None
    ) -> Sequence[ClaimedJob]:
        wanted = dict(partition or {})
        due = [s for s in self.store.jobs if s.status == "pending" and s.job.kind in kinds and s.job.run_at <= NOW
               and wanted.items() <= dict(s.job.arguments).items()]  # fmt: skip
        claimed = []
        for stored in due[:limit]:
            stored.status, stored.attempt = "running", stored.attempt + 1
            job = stored.job
            claimed.append(ClaimedJob(stored.id, job.kind, job.run_at, stored.attempt, 3, job.arguments))
        return claimed

    def _find(self, job_id: UUID) -> StoredJob:
        return next(stored for stored in self.store.jobs if stored.id == job_id)

    async def complete(self, job_id: UUID) -> None:
        self._find(job_id).status = "done"

    async def retry_later(self, job_id: UUID, run_at: datetime, error: str) -> None:
        stored = self._find(job_id)
        stored.status, stored.error, stored.job = "pending", error, replace(stored.job, run_at=run_at)

    async def fail(self, job_id: UUID, error: str) -> None:
        stored = self._find(job_id)
        stored.status, stored.error = "failed", error

    async def cancel(self, dedup_key: str) -> None:
        for stored in self.store.jobs:
            if stored.job.dedup_key == dedup_key and stored.status == "pending":
                stored.status = "cancelled"
