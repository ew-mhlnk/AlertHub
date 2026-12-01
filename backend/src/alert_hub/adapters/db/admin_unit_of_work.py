"""PostgreSQL: транзакция админ-действия — изменение и AuditLog коммитятся вместе (AGENTS 4, пп. 21, 29)."""

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncTransaction

from alert_hub.adapters.db.api_client_admin import SqlApiClientAdmin
from alert_hub.adapters.db.audit_log import SqlAuditLog
from alert_hub.adapters.db.console_users import SqlConsoleUsers, SqlDeliveryReports
from alert_hub.adapters.db.directories import SqlDirectories
from alert_hub.adapters.db.dlq_admin import SqlDlqAdmin
from alert_hub.adapters.db.employee_admin import SqlEmployeeAdmin, SqlMessengerLinkCodes
from alert_hub.adapters.db.unit_of_work import TransactionNotStartedError
from alert_hub.adapters.db.webhook_subscriptions import SqlWebhookSubscriptions


class SqlAdminUnitOfWork:
    """Реализация AdminUnitOfWork и ConsoleUnitOfWork. Без commit() всё откатывается при выходе."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._connection: AsyncConnection | None = None
        self._transaction: AsyncTransaction | None = None

    async def __aenter__(self) -> Self:
        """Берёт соединение из пула и открывает транзакцию."""
        self._connection = await self._engine.connect()
        self._transaction = await self._connection.begin()
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None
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
    def api_clients(self) -> SqlApiClientAdmin:
        """Клиенты API."""
        return SqlApiClientAdmin(self._active())

    @property
    def dlq(self) -> SqlDlqAdmin:
        """Сообщения DLQ."""
        return SqlDlqAdmin(self._active())

    @property
    def webhooks(self) -> SqlWebhookSubscriptions:
        """Подписки webhooks."""
        return SqlWebhookSubscriptions(self._active())

    @property
    def directories(self) -> SqlDirectories:
        """Справочники и их история."""
        return SqlDirectories(self._active())

    @property
    def employee_admin(self) -> SqlEmployeeAdmin:
        """Сотрудники для консоли."""
        return SqlEmployeeAdmin(self._active())

    @property
    def link_codes(self) -> SqlMessengerLinkCodes:
        """Коды привязки мессенджера."""
        return SqlMessengerLinkCodes(self._active())

    @property
    def console_users(self) -> SqlConsoleUsers:
        """Пользователи консоли."""
        return SqlConsoleUsers(self._active())

    @property
    def delivery_reports(self) -> SqlDeliveryReports:
        """Сводки журнала доставки."""
        return SqlDeliveryReports(self._active())

    @property
    def audit(self) -> SqlAuditLog:
        """AuditLog."""
        return SqlAuditLog(self._active())

    def _active(self) -> AsyncConnection:
        if self._connection is None:
            raise TransactionNotStartedError("Репозиторий запрошен вне транзакции")
        return self._connection
