"""Порты контроля молчания: связь с PFT, снимок трекеров, ступени алертов, параметры (FR-7…FR-10, FR-15, FR-16)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.audit import AuditLogWriter
from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.ports.scheduled_jobs import ScheduledJobQueue
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.domain.liveness.link import PftLinkState
from alert_hub.domain.liveness.snapshot import UnitWatch
from alert_hub.domain.liveness.thresholds import SilenceThreshold, TripContext
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.unit import LastSeen, Unit


@dataclass(frozen=True, slots=True)
class LivenessParameters:
    """Параметры из справочника parameters (FR-11).

    heartbeat_timeout — нет heartbeat дольше — FR-7 (ТЗ 4.1: 2 минуты). check_interval — период проверки.
    grace — пауза FR-8/FR-9 после восстановления связи и старта воркера (AGENTS 4, п. 25).
    """

    heartbeat_timeout: timedelta
    check_interval: timedelta
    grace: timedelta


class LivenessParametersSource(Protocol):
    """Чтение параметров контроля молчания."""

    async def load(self) -> LivenessParameters:
        """Текущие параметры. Нет ключа — MissingParameterError."""
        ...


class PftLinkRepository(Protocol):
    """Строка состояния связи с PFT. Чтение — с блокировкой: heartbeat и проверка идут по очереди (AGENTS 9.2)."""

    async def lock(self) -> PftLinkState:
        """Состояние под блокировкой строки до конца транзакции."""
        ...

    async def record_heartbeat(self, sent_at: datetime) -> None:
        """Запоминает heartbeat; более старый не затирает более новый."""
        ...

    async def start_watch(self, started_at: datetime, grace_until: datetime) -> None:
        """Воркер начал слушать heartbeat: отсчёт FR-7 и пауза FR-8/FR-9 начинаются заново."""
        ...

    async def set_grace(self, grace_until: datetime) -> None:
        """Пауза FR-8/FR-9 до этого момента (после восстановления связи)."""
        ...


class SilenceWatchReader(Protocol):
    """Данные для проверки молчания: одним запросом на каждую таблицу, без перебора трекеров (NFR-3)."""

    async def units(self, now: datetime) -> Sequence[UnitWatch]:
        """Все трекеры реестра с текущим рейсом и признаком обслуживания на момент now."""
        ...

    async def last_seen(self) -> Sequence[LastSeen]:
        """LastSeen из PostgreSQL (сброшенный из Redis кэш)."""
        ...

    async def latest_alerts(self, type_codes: Sequence[str], since: datetime) -> Sequence[Alert]:
        """Последний алерт на трекер и датчик для типов: все открытые и закрытые, сработавшие после since."""
        ...

    async def thresholds(self) -> Sequence[SilenceThreshold]:
        """Справочник liveness_thresholds."""
        ...


class LivenessLevels(Protocol):
    """До какой ступени лестницы порогов дошёл алерт молчания: ступень не подключается дважды."""

    async def level_of(self, alert_id: UUID) -> int | None:
        """Подключённая ступень или None — ещё ни одной."""
        ...

    async def save(self, alert_id: UUID, level: int, context: TripContext) -> None:
        """Запоминает ступень (вставка или обновление)."""
        ...


@dataclass(frozen=True, slots=True)
class MaintenanceState:
    """Новое состояние режима обслуживания. monitoring_since — новый отсчёт молчания (при выходе из режима)."""

    unit_id: str
    enabled: bool
    until: datetime | None
    reason: str | None
    monitoring_since: datetime | None = None


class MaintenanceRepository(Protocol):
    """Режим обслуживания трекера (FR-16)."""

    async def lock(self, unit_id: str) -> Unit | None:
        """Трекер под блокировкой строки или None — неизвестен."""
        ...

    async def save(self, state: MaintenanceState) -> None:
        """Сохраняет режим; monitoring_since меняется, только если задан."""
        ...


class LivenessStore(TechnicalAlertStore, Protocol):
    """Всё, что пишет контроль молчания, в одной транзакции: алерты, получатели, журнал, состояние связи."""

    @property
    def pft_link(self) -> PftLinkRepository:
        """Связь с PFT."""
        ...

    @property
    def silence_watch(self) -> SilenceWatchReader:
        """Чтение снимка."""
        ...

    @property
    def liveness_levels(self) -> LivenessLevels:
        """Ступени алертов молчания."""
        ...


class LivenessUnitOfWork(UnitOfWork, LivenessStore, Protocol):
    """Транзакция контроля молчания."""


LivenessUnitOfWorkFactory = Callable[[], LivenessUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""


class MaintenanceUnitOfWork(UnitOfWork, Protocol):
    """Транзакция изменения режима обслуживания: трекер, AuditLog и задача снятия по сроку."""

    @property
    def maintenance(self) -> MaintenanceRepository:
        """Режим обслуживания."""
        ...

    @property
    def audit(self) -> AuditLogWriter:
        """AuditLog."""
        ...

    @property
    def jobs(self) -> ScheduledJobQueue:
        """Задача снятия режима по сроку."""
        ...


MaintenanceUnitOfWorkFactory = Callable[[], MaintenanceUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""


class HeartbeatParser(Protocol):
    """Проверка heartbeat PFT по контракту (pft-telemetry.schema.json, heartbeatMessage)."""

    def parse(self, routing_key: str, body: bytes) -> datetime:
        """Время отправки heartbeat (sent_at, UTC). Не прошёл проверку — InvalidTelemetryError."""
        ...
