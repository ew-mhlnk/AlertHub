"""PostgreSQL: транзакция приёма данных, правил и алертов и репозитории внутри неё (NFR-1; AGENTS 3, п. 3)."""

from datetime import timedelta
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncTransaction

from alert_hub.adapters.db.alert_journal import SqlEvidence, SqlTimeline
from alert_hub.adapters.db.alert_types import SqlAlertTypes
from alert_hub.adapters.db.alerts import SqlAlerts
from alert_hub.adapters.db.ingestion import SqlDeadLetters, SqlLastSeenStore, SqlProcessedMessages
from alert_hub.adapters.db.readings import SqlReadings
from alert_hub.adapters.db.scheduled_jobs import SqlScheduledJobs
from alert_hub.adapters.db.trips import SqlTrips
from alert_hub.adapters.db.units import SqlUnits

PFT_SOURCE = "pft"
TMS_SOURCE = "tms"


class TransactionNotStartedError(Exception):
    """Репозиторий запрошен вне блока async with."""


class SqlIngestionUnitOfWork:
    """Реализация IngestionUnitOfWork. Без commit() всё откатывается при выходе из блока."""

    def __init__(self, engine: AsyncEngine, worker_id: str, job_lease: timedelta) -> None:
        self._engine = engine
        self._worker_id = worker_id
        self._job_lease = job_lease
        self._connection: AsyncConnection | None = None
        self._transaction: AsyncTransaction | None = None

    async def __aenter__(self) -> Self:
        """Берёт соединение из пула и открывает транзакцию."""
        self._connection = await self._engine.connect()
        self._transaction = await self._connection.begin()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Откатывает незакоммиченную транзакцию и возвращает соединение в пул."""
        if self._transaction is not None and self._transaction.is_active:
            await self._transaction.rollback()
        if self._connection is not None:
            await self._connection.close()
        self._transaction = None
        self._connection = None

    async def commit(self) -> None:
        """Фиксирует транзакцию."""
        if self._transaction is None:
            raise TransactionNotStartedError("commit вне транзакции")
        await self._transaction.commit()

    @property
    def processed_messages(self) -> SqlProcessedMessages:
        """Дедупликация сообщений PFT."""
        return SqlProcessedMessages(self._active(), PFT_SOURCE)

    @property
    def units(self) -> SqlUnits:
        """Трекеры и seq."""
        return SqlUnits(self._active())

    @property
    def jobs(self) -> SqlScheduledJobs:
        """Отложенные задачи."""
        return SqlScheduledJobs(self._active(), self._worker_id, self._job_lease)

    @property
    def dead_letters(self) -> SqlDeadLetters:
        """dlq_messages."""
        return SqlDeadLetters(self._active())

    @property
    def last_seen(self) -> SqlLastSeenStore:
        """LastSeen в PostgreSQL."""
        return SqlLastSeenStore(self._active())

    @property
    def tms_messages(self) -> SqlProcessedMessages:
        """Дедупликация событий TmsBridge."""
        return SqlProcessedMessages(self._active(), TMS_SOURCE)

    @property
    def readings(self) -> SqlReadings:
        """Показания для правил."""
        return SqlReadings(self._active())

    @property
    def trips(self) -> SqlTrips:
        """Рейсы."""
        return SqlTrips(self._active())

    @property
    def alerts(self) -> SqlAlerts:
        """Алерты."""
        return SqlAlerts(self._active())

    @property
    def timeline(self) -> SqlTimeline:
        """Журнал алерта."""
        return SqlTimeline(self._active())

    @property
    def evidence(self) -> SqlEvidence:
        """Доказательства нарушения."""
        return SqlEvidence(self._active())

    @property
    def alert_types(self) -> SqlAlertTypes:
        """Справочник типов алертов."""
        return SqlAlertTypes(self._active())

    def _active(self) -> AsyncConnection:
        if self._connection is None:
            raise TransactionNotStartedError("Репозиторий доступен только внутри async with")
        return self._connection
