"""Порты консоли администрирования: сотрудники, роли пользователей, каналы и журнал webhooks.

Всё, что раньше настраивалось только в коде или БД, администратор делает в консоли; каждое изменение — в AuditLog.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.audit import AuditLogWriter
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.domain.identity.console_roles import ConsoleRole
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.enums import Channel, IdentitySystem


class EmployeeSort(StrEnum):
    """Поля сортировки сотрудников: имя, сколько привязок и сколько каналов отключено."""

    FULL_NAME = "full_name"
    IDENTITIES = "identities"
    MUTED_CHANNELS = "muted_channels"


class WebhookDeliverySort(StrEnum):
    """Поля сортировки отправок webhook."""

    CREATED_AT = "created_at"
    EVENT_TYPE = "event_type"
    ATTEMPTS = "attempts"
    STATUS = "status"


@dataclass(frozen=True, slots=True)
class EmployeeQuery:
    """Поиск сотрудников: текст по ФИО и почте и/или точный список ID."""

    text: str | None
    ids: tuple[UUID, ...]
    page: PageRequest


@dataclass(frozen=True, slots=True)
class TmsPosition:
    """Должность TMS, на которой сейчас кто-то работает. title = None — TMS ещё не прислала название."""

    code: str
    title: str | None
    employees: int


class EmployeeAdmin(Protocol):
    """Сотрудники для администратора."""

    async def search(self, query: EmployeeQuery) -> Page[Employee]:
        """Сотрудники по ФИО (от А до Я), активные первыми."""
        ...

    async def get(self, employee_id: UUID) -> Employee | None:
        """Сотрудник или None."""
        ...

    async def positions(self) -> Sequence[TmsPosition]:
        """Должности работающих сотрудников по названию."""
        ...

    async def set_muted_channels(self, employee_id: UUID, channels: frozenset[Channel]) -> bool:
        """False — сотрудника нет."""
        ...

    async def link_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str) -> UUID:
        """Связывает ID; возвращает владельца (другой сотрудник — ID занят)."""
        ...

    async def unlink_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str | None) -> int:
        """Удаляет один ID сотрудника в системе (None — все); возвращает, сколько удалено."""
        ...


class MessengerLinkCodes(Protocol):
    """Одноразовые коды привязки мессенджера (хранится только хэш)."""

    async def add(self, code_hash: str, employee_id: UUID, system: IdentitySystem, expires_at: datetime) -> None:
        """Сохраняет новый код."""
        ...

    async def consume(self, code_hash: str, system: IdentitySystem, now: datetime) -> UUID | None:
        """Гасит действующий код и возвращает сотрудника; None — кода нет, истёк или уже использован."""
        ...


@dataclass(frozen=True, slots=True)
class ConsoleUserRecord:
    """Пользователь консоли: subject из SSO, имя для людей и роли, выданные в консоли."""

    subject: str
    display_name: str | None
    roles: frozenset[ConsoleRole]
    last_seen_at: datetime | None
    updated_by: str | None
    roles_updated_at: datetime | None


class ConsoleUserAdmin(Protocol):
    """Пользователи консоли и их роли."""

    async def list_users(self) -> Sequence[ConsoleUserRecord]:
        """Все пользователи по имени."""
        ...

    async def get(self, subject: str) -> ConsoleUserRecord | None:
        """Пользователь или None."""
        ...

    async def set_roles(
        self, subject: str, display_name: str | None, roles: frozenset[ConsoleRole], updated_by: str
    ) -> ConsoleUserRecord:
        """Задаёт роли (заводит пользователя, если его ещё нет)."""
        ...

    async def subjects_with_role(self, role: ConsoleRole) -> Sequence[str]:
        """У кого есть роль (чтобы не остаться без администратора)."""
        ...


class ConsoleAccess(Protocol):
    """Роли пользователя при входе: выданные в консоли, а до первой выдачи — из токена SSO."""

    async def effective_roles(
        self, subject: str, display_name: str | None, token_roles: frozenset[ConsoleRole]
    ) -> frozenset[ConsoleRole]:
        """Запоминает пользователя при первом входе и возвращает его действующие роли."""
        ...


@dataclass(frozen=True, slots=True)
class ChannelStats:
    """Доставка по каналу за период: сколько ушло, сколько не дошло и последняя ошибка."""

    channel: Channel
    delivered: int
    failed: int
    last_error: str | None
    last_error_at: datetime | None


@dataclass(frozen=True, slots=True)
class WebhookDeliveryRecord:
    """Отправка события подписчику webhooks: статус задачи, число попыток и последняя ошибка."""

    id: UUID
    event_type: str | None
    attempts: int
    status: str
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class DeliveryReports(Protocol):
    """Сводки журнала доставки для консоли."""

    async def channel_stats(self, since: datetime) -> Sequence[ChannelStats]:
        """Статистика по каналам с момента since (каналы без попыток не возвращаются)."""
        ...

    async def webhook_deliveries(self, subscription_id: UUID, page: PageRequest) -> Page[WebhookDeliveryRecord]:
        """Отправки по подписке, новые первыми."""
        ...


class ConsoleUnitOfWork(UnitOfWork, Protocol):
    """Транзакция действия в консоли: изменение и AuditLog коммитятся вместе."""

    @property
    def employee_admin(self) -> EmployeeAdmin:
        """Сотрудники."""
        ...

    @property
    def link_codes(self) -> MessengerLinkCodes:
        """Коды привязки мессенджера."""
        ...

    @property
    def console_users(self) -> ConsoleUserAdmin:
        """Пользователи консоли."""
        ...

    @property
    def delivery_reports(self) -> DeliveryReports:
        """Сводки доставки."""
        ...

    @property
    def audit(self) -> AuditLogWriter:
        """AuditLog."""
        ...


ConsoleUnitOfWorkFactory = Callable[[], ConsoleUnitOfWork]


class EmployeeNotFoundError(Exception):
    """Сотрудника нет: 404."""


class IdentityTakenError(Exception):
    """ID во внешней системе уже привязан к другому сотруднику: 409."""


class LastAdminError(Exception):
    """Нельзя снять роль администратора с последнего администратора: 409."""


class ChannelNotConfiguredError(Exception):
    """Канал не подключён на сервере (нет настроек в окружении): 409."""


class MessengerLinkUnavailableError(Exception):
    """Привязка по ссылке не настроена (нет имени бота): 409."""
