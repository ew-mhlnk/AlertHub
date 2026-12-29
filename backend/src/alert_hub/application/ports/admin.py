"""Порты админ-API (этап 7): клиенты API, разбор DLQ и справочники (ТЗ 7.2; AGENTS 4, пп. 21, 22, 29).

Каждое действие администратора пишется в AuditLog в той же транзакции, что и само изменение.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.audit import AuditLogWriter
from alert_hub.application.ports.directories import DirectoryStore
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.application.ports.webhooks import WebhookSubscriptions
from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class NewApiClient:
    """Что задаёт администратор при выдаче ключа."""

    name: str
    scopes: frozenset[str]
    identity_system: IdentitySystem | None


@dataclass(frozen=True, slots=True)
class ApiClientRecord:
    """Клиент API в админке. Ключа здесь нет: в БД только его хэш (AGENTS 3, п. 8)."""

    id: UUID
    name: str
    scopes: frozenset[str]
    identity_system: IdentitySystem | None
    active: bool
    created_at: datetime


class DlqSort(StrEnum):
    """Поля сортировки сообщений DLQ."""

    RECEIVED_AT = "received_at"
    SOURCE = "source"
    ERROR = "error"
    STATUS = "status"


class DlqStatus(StrEnum):
    """Состояние сообщения в dlq_messages."""

    NEW = "new"
    REPLAYED = "replayed"
    DISCARDED = "discarded"


@dataclass(frozen=True, slots=True)
class DlqRecord:
    """Сообщение из dlq_messages с сырым телом."""

    id: UUID
    source: str
    routing_key: str
    message_id: str | None
    error: str
    body: bytes
    received_at: datetime
    status: DlqStatus


class ApiClientAdmin(Protocol):
    """Таблица api_clients для администратора."""

    async def list_clients(self, page: PageRequest) -> Page[ApiClientRecord]:
        """Клиенты от новых к старым."""
        ...

    async def create(self, client: NewApiClient, key_hash: str) -> ApiClientRecord:
        """Заводит активного клиента с хэшем ключа."""
        ...

    async def deactivate(self, client_id: UUID) -> ApiClientRecord | None:
        """Отключает клиента (строку не удаляем — на неё ссылается AuditLog). None — клиента нет."""
        ...


class DlqAdmin(Protocol):
    """Таблица dlq_messages для разбора дежурным."""

    async def list_messages(self, status: DlqStatus | None, page: PageRequest) -> Page[DlqRecord]:
        """Сообщения от новых к старым; status = None — все."""
        ...

    async def lock(self, message_id: UUID) -> DlqRecord | None:
        """Сообщение под блокировкой строки до конца транзакции или None."""
        ...

    async def resolve(self, message_id: UUID, status: DlqStatus, resolved_by: str) -> DlqRecord:
        """Отмечает сообщение повторённым или выброшенным."""
        ...


class AdminUnitOfWork(UnitOfWork, Protocol):
    """Транзакция админ-действия: изменение и запись AuditLog коммитятся вместе."""

    @property
    def api_clients(self) -> ApiClientAdmin:
        """Клиенты API."""
        ...

    @property
    def dlq(self) -> DlqAdmin:
        """Сообщения DLQ."""
        ...

    @property
    def webhooks(self) -> WebhookSubscriptions:
        """Подписки webhooks."""
        ...

    @property
    def directories(self) -> DirectoryStore:
        """Справочники и их история."""
        ...

    @property
    def audit(self) -> AuditLogWriter:
        """AuditLog."""
        ...


AdminUnitOfWorkFactory = Callable[[], AdminUnitOfWork]


class DeadLetterReplayer(Protocol):
    """Публикует сообщение DLQ обратно в его exchange с тем же routing key (с подтверждением брокера)."""

    async def replay(self, record: DlqRecord) -> None:
        """Ошибка публикации — исключение: статус сообщения тогда не меняется."""
        ...


class ApiClientNotFoundError(Exception):
    """Клиента нет: 404."""


class DlqMessageNotFoundError(Exception):
    """Сообщения нет: 404."""


class DlqMessageResolvedError(Exception):
    """Сообщение уже повторено или выброшено: 409."""


class DlqReplayUnsupportedError(Exception):
    """Неизвестно, куда вернуть сообщение (источник без своей очереди): 409, решение — выбросить."""
