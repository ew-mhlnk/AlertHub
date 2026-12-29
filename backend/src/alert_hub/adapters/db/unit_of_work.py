"""PostgreSQL: транзакция приёма данных, правил, алертов и уведомлений и репозитории внутри неё.

NFR-1; AGENTS 3, пп. 3, 10: алерт, его получатели и задачи отправки коммитятся одной транзакцией.
"""

from datetime import timedelta
from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncTransaction

from alert_hub.adapters.db.alert_journal import SqlEvidence, SqlTimeline
from alert_hub.adapters.db.alert_types import SqlAlertTypes
from alert_hub.adapters.db.alerts import SqlAlerts
from alert_hub.adapters.db.assignments import SqlAssignments
from alert_hub.adapters.db.audit_log import SqlAuditLog
from alert_hub.adapters.db.deliveries import SqlDeliveries
from alert_hub.adapters.db.document_checks import SqlDocumentChecks
from alert_hub.adapters.db.employees import SqlEmployees, SqlTripResponsibles
from alert_hub.adapters.db.ingestion import SqlDeadLetters, SqlLastSeenStore, SqlProcessedMessages
from alert_hub.adapters.db.liveness import SqlLivenessLevels, SqlPftLink
from alert_hub.adapters.db.maintenance import SqlMaintenance
from alert_hub.adapters.db.reaction_links import SqlReactionLinks
from alert_hub.adapters.db.readings import SqlReadings
from alert_hub.adapters.db.recipients import SqlRecipients
from alert_hub.adapters.db.scheduled_jobs import SqlScheduledJobs
from alert_hub.adapters.db.silence_watch import SqlSilenceWatch
from alert_hub.adapters.db.templates import SqlTemplates
from alert_hub.adapters.db.tms_orders import SqlTmsOrders
from alert_hub.adapters.db.trips import SqlTrips
from alert_hub.adapters.db.units import SqlUnits
from alert_hub.adapters.db.webhook_subscriptions import SqlWebhookSubscriptions
from alert_hub.application.use_cases.webhook_jobs import TimelineWithWebhooks

PFT_SOURCE = "pft"
TMS_SOURCE = "tms"
API_EVENTS_SOURCE = "api"


class TransactionNotStartedError(Exception):
    """Репозиторий запрошен вне блока async with."""


class SqlIngestionUnitOfWork:
    """Реализация IngestionUnitOfWork и NotificationUnitOfWork. Без commit() всё откатывается при выходе."""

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
    def api_events(self) -> SqlProcessedMessages:
        """Дедупликация событий POST /events по (source, event_id)."""
        return SqlProcessedMessages(self._active(), API_EVENTS_SOURCE)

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
    def timeline(self) -> TimelineWithWebhooks:
        """Журнал алерта; события для подписчиков сразу ставят задачу webhook (AGENTS 3, п. 10)."""
        return TimelineWithWebhooks(SqlTimeline(self._active()), self.jobs)

    @property
    def webhooks(self) -> SqlWebhookSubscriptions:
        """Подписки webhooks."""
        return SqlWebhookSubscriptions(self._active())

    @property
    def evidence(self) -> SqlEvidence:
        """Доказательства нарушения."""
        return SqlEvidence(self._active())

    @property
    def alert_types(self) -> SqlAlertTypes:
        """Справочник типов алертов."""
        return SqlAlertTypes(self._active())

    @property
    def assignments(self) -> SqlAssignments:
        """Получатели алертов."""
        return SqlAssignments(self._active())

    @property
    def recipients(self) -> SqlRecipients:
        """Матрица получателей и роли."""
        return SqlRecipients(self._active())

    @property
    def employees(self) -> SqlEmployees:
        """Сотрудники."""
        return SqlEmployees(self._active())

    @property
    def trip_responsibles(self) -> SqlTripResponsibles:
        """Ответственные по рейсу."""
        return SqlTripResponsibles(self._active())

    @property
    def tms_orders(self) -> SqlTmsOrders:
        """Заказы вне открытых рейсов."""
        return SqlTmsOrders(self._active())

    @property
    def deliveries(self) -> SqlDeliveries:
        """Журнал доставки."""
        return SqlDeliveries(self._active())

    @property
    def reaction_links(self) -> SqlReactionLinks:
        """Ссылки реакции."""
        return SqlReactionLinks(self._active())

    @property
    def templates(self) -> SqlTemplates:
        """Шаблоны уведомлений."""
        return SqlTemplates(self._active())

    @property
    def audit(self) -> SqlAuditLog:
        """Журнал административных действий."""
        return SqlAuditLog(self._active())

    @property
    def pft_link(self) -> SqlPftLink:
        """Связь с PFT (FR-7)."""
        return SqlPftLink(self._active())

    @property
    def silence_watch(self) -> SqlSilenceWatch:
        """Снимок для проверки молчания (FR-8…FR-10)."""
        return SqlSilenceWatch(self._active())

    @property
    def liveness_levels(self) -> SqlLivenessLevels:
        """Ступени алертов молчания."""
        return SqlLivenessLevels(self._active())

    @property
    def maintenance(self) -> SqlMaintenance:
        """Режим обслуживания трекеров (FR-16)."""
        return SqlMaintenance(self._active())

    @property
    def document_checks(self) -> SqlDocumentChecks:
        """Прошлые проверки документов и открытые рейсы (FR-5, FR-6)."""
        return SqlDocumentChecks(self._active())

    def _active(self) -> AsyncConnection:
        if self._connection is None:
            raise TransactionNotStartedError("Репозиторий доступен только внутри async with")
        return self._connection
