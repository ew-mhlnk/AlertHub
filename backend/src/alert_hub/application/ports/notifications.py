"""Порты модуля Notifications: журнал доставки, ссылки реакции, шаблоны, параметры.

FR-50…FR-53; AGENTS 4, пп. 17, 26.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.audit import AuditLogWriter
from alert_hub.application.ports.employees import EmployeeRepository
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus, RetrySchedule
from alert_hub.domain.notifications.digest import DigestPolicy
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose


@dataclass(frozen=True, slots=True)
class DeliveryRecord:
    """Строка журнала доставки (FR-52): канал, получатель, попытка, результат, ошибка.

    Адрес — только маскированный, текст сообщения не хранится (AGENTS 4, п. 23).
    """

    assignment_id: UUID
    channel: Channel
    attempt: int
    status: DeliveryStatus
    address_masked: str | None
    error: str | None
    sent_at: datetime | None
    is_fallback: bool = False


class DeliveryJournal(Protocol):
    """Журнал доставки deliveries: только добавление (AGENTS 3, п. 12)."""

    async def append(self, record: DeliveryRecord) -> None:
        """Добавляет попытку."""
        ...

    async def has_delivered(self, assignment_id: UUID, count_cabinet: bool = True) -> bool:
        """Дошло ли до получателя хоть одно уведомление по этому назначению (любым каналом)."""
        ...

    async def delivered_to_employee_since(self, employee_id: UUID, since: datetime) -> int:
        """Сколько уведомлений сотрудник получил начиная с since — для сводок (AGENTS 4, п. 26)."""
        ...

    async def awaiting_digest(self, employee_id: UUID, channel: Channel) -> Sequence[UUID]:
        """Назначения, отложенные в сводку по каналу и ещё не отправленные (нет более поздней попытки)."""
        ...


@dataclass(frozen=True, slots=True)
class NewReactionLink:
    """Ссылка реакции: в БД только хэш токена (ТЗ 6.2; AGENTS 3, п. 8)."""

    token_hash: str
    assignment_id: UUID
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class StoredReactionLink:
    """Сохранённая ссылка: к какому назначению, до какого времени и использована ли."""

    assignment_id: UUID
    expires_at: datetime
    used_at: datetime | None


class ReactionLinkStore(Protocol):
    """Одноразовые ссылки реакции (FR-34)."""

    async def add(self, link: NewReactionLink) -> None:
        """Сохраняет новую ссылку."""
        ...

    async def find(self, token_hash: str) -> StoredReactionLink | None:
        """Ссылка по хэшу токена без изменения (GET карточки не тратит токен, AGENTS 4, п. 17)."""
        ...

    async def consume(self, token_hash: str, now: datetime) -> UUID | None:
        """Атомарно тратит ссылку: возвращает назначение или None, если ссылки нет, она истекла или уже использована.

        Одна команда UPDATE ... WHERE used_at IS NULL: две одновременные реакции не пройдут обе (AGENTS 9.2).
        """
        ...


class TemplateCatalog(Protocol):
    """Справочник notification_templates (FR-53)."""

    async def find(
        self, alert_type_code: str | None, purpose: TemplatePurpose, channel: Channel
    ) -> MessageTemplate | None:
        """Шаблон типа алерта, а если его нет — общий шаблон канала (alert_type_code = NULL)."""
        ...


@dataclass(frozen=True, slots=True)
class NotificationParameters:
    """Параметры уведомлений из справочника parameters (FR-11, FR-51; AGENTS 4, пп. 17, 26; NFR-6).

    zone — часовой пояс текста уведомлений (до Employee.timezone, AGENTS 11.2); link_ttl — срок жизни ссылки.
    """

    retry: RetrySchedule
    link_ttl: timedelta
    zone: tzinfo
    digest: DigestPolicy


class NotificationParametersSource(Protocol):
    """Чтение параметров уведомлений."""

    async def load(self) -> NotificationParameters:
        """Текущие параметры. Нет ключа или неверный формат — MissingParameterError."""
        ...


class NotificationStore(AlertsStore, Protocol):
    """Всё, что нужно отправке уведомления и реакции, в одной транзакции."""

    @property
    def deliveries(self) -> DeliveryJournal:
        """Журнал доставки."""
        ...

    @property
    def reaction_links(self) -> ReactionLinkStore:
        """Ссылки реакции."""
        ...

    @property
    def templates(self) -> TemplateCatalog:
        """Шаблоны."""
        ...

    @property
    def employees(self) -> EmployeeRepository:
        """Сотрудники: адреса каналов и поиск по ExternalIdentity."""
        ...

    @property
    def audit(self) -> AuditLogWriter:
        """Журнал административных действий (ручное закрытие, AGENTS 4, п. 10)."""
        ...


class NotificationUnitOfWork(UnitOfWork, NotificationStore, Protocol):
    """Транзакция модуля Notifications."""


class NotificationUnitOfWorkFactory(Protocol):
    """Каждый вызов открывает новую транзакцию."""

    def __call__(self) -> NotificationUnitOfWork:
        """Новая транзакция."""
        ...
