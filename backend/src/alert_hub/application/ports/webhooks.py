"""Порты webhooks: подписки, шифрование секрета, проверка адреса и отправка (ТЗ 7.2; AGENTS 3, п. 8; 4, п. 28).

Секрет подписи хранится зашифрованным (AES-GCM), а не хэшем: HMAC считается только по исходному секрету (D-3).
Адрес проверяется при создании подписки и перед каждой отправкой: локальные и приватные сети запрещены (SSRF).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.pages import Page, PageRequest


@dataclass(frozen=True, slots=True)
class EncryptedSecret:
    """Зашифрованный секрет и версия ключа шифрования (для ротации, AGENTS 4, п. 24)."""

    ciphertext: bytes
    key_version: int


@dataclass(frozen=True, slots=True)
class WebhookSubscription:
    """Подписка без секрета."""

    id: UUID
    url: str
    events: frozenset[str]
    active: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class NewWebhookSubscription:
    """Новая подписка. api_client_id — клиент, создавший её через API (None — пользователь консоли)."""

    url: str
    events: frozenset[str]
    api_client_id: UUID | None
    created_by: str


class WebhookSubscriptions(Protocol):
    """Таблица webhook_subscriptions."""

    async def list_subscriptions(self, page: PageRequest) -> Page[WebhookSubscription]:
        """Подписки от новых к старым."""
        ...

    async def create(self, subscription: NewWebhookSubscription, secret: EncryptedSecret) -> WebhookSubscription:
        """Заводит активную подписку."""
        ...

    async def deactivate(self, subscription_id: UUID) -> bool:
        """Отключает подписку (строку не удаляем: на неё ссылаются задачи и AuditLog). False — подписки нет."""
        ...

    async def active_for(self, event_type: str) -> Sequence[WebhookSubscription]:
        """Активные подписки на этот тип события."""
        ...

    async def secret_of(self, subscription_id: UUID) -> tuple[WebhookSubscription, EncryptedSecret] | None:
        """Подписка и её зашифрованный секрет или None."""
        ...


class SecretCipher(Protocol):
    """Шифрование секретов webhooks ключом из хранилища секретов."""

    def encrypt(self, secret: str) -> EncryptedSecret:
        """Шифрует текущим ключом."""
        ...

    def decrypt(self, secret: EncryptedSecret) -> str:
        """Расшифровывает ключом нужной версии."""
        ...


class WebhookUrlGuard(Protocol):
    """Защита от SSRF (AGENTS 9.4)."""

    async def check(self, url: str) -> None:
        """Адрес https и все его IP публичные; иначе UnsafeWebhookUrlError."""
        ...


class WebhookSender(Protocol):
    """HTTP POST подписчику."""

    async def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> int:
        """Код ответа. Таймаут и ошибка соединения — исключение."""
        ...


class UnsafeWebhookUrlError(Exception):
    """Адрес не https или ведёт в локальную или приватную сеть: 422."""


class WebhookSubscriptionNotFoundError(Exception):
    """Подписки нет: 404."""


class WebhookDeliveryError(Exception):
    """Подписчик ответил не 2xx: задача повторится позже (FR-51)."""
