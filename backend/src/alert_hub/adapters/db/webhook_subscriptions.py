"""PostgreSQL: подписки webhooks, секрет — зашифрованным (ТЗ 7.2; AGENTS 3, п. 8; D-3)."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.paging import cursor_values, page_of
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.application.ports.webhooks import EncryptedSecret, NewWebhookSubscription, WebhookSubscription

_COLUMNS = "id, url, events, active, created_at"
_LIST = text(
    f"SELECT {_COLUMNS} FROM webhook_subscriptions WHERE CAST(:after_at AS timestamptz) IS NULL "
    "OR (created_at, id) < (CAST(:after_at AS timestamptz), :after_id) ORDER BY created_at DESC, id DESC LIMIT :limit"
)
_CREATE = text(
    "INSERT INTO webhook_subscriptions (api_client_id, created_by, url, events, secret_encrypted, secret_key_version) "
    f"VALUES (:api_client_id, :created_by, :url, :events, :secret, :key_version) RETURNING {_COLUMNS}"
)
_DEACTIVATE = text("UPDATE webhook_subscriptions SET active = false WHERE id = :id RETURNING id")
_ACTIVE_FOR = text(f"SELECT {_COLUMNS} FROM webhook_subscriptions WHERE active AND :event_type = ANY(events)")
_SECRET = text(f"SELECT {_COLUMNS}, secret_encrypted, secret_key_version FROM webhook_subscriptions WHERE id = :id")


class SqlWebhookSubscriptions:
    """Реализация WebhookSubscriptions в текущей транзакции."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def list_subscriptions(self, page: PageRequest) -> Page[WebhookSubscription]:
        """Подписки от новых к старым."""
        rows = (await self._connection.execute(_LIST, cursor_values(page))).all()
        return page_of([_subscription(row) for row in rows], page, lambda item: (item.created_at, item.id))

    async def create(self, subscription: NewWebhookSubscription, secret: EncryptedSecret) -> WebhookSubscription:
        """Заводит активную подписку."""
        values = {
            "api_client_id": subscription.api_client_id,
            "created_by": subscription.created_by,
            "url": subscription.url,
            "events": sorted(subscription.events),
            "secret": secret.ciphertext,
            "key_version": secret.key_version,
        }
        return _subscription((await self._connection.execute(_CREATE, values)).one())

    async def deactivate(self, subscription_id: UUID) -> bool:
        """Отключает подписку; False — подписки нет."""
        return (await self._connection.execute(_DEACTIVATE, {"id": subscription_id})).first() is not None

    async def active_for(self, event_type: str) -> Sequence[WebhookSubscription]:
        """Активные подписки на тип события."""
        rows = (await self._connection.execute(_ACTIVE_FOR, {"event_type": event_type})).all()
        return [_subscription(row) for row in rows]

    async def secret_of(self, subscription_id: UUID) -> tuple[WebhookSubscription, EncryptedSecret] | None:
        """Подписка и зашифрованный секрет."""
        row = (await self._connection.execute(_SECRET, {"id": subscription_id})).first()
        if row is None:
            return None
        return _subscription(row), EncryptedSecret(bytes(row.secret_encrypted), row.secret_key_version)


def _subscription(row: Row[Any]) -> WebhookSubscription:
    return WebhookSubscription(row.id, row.url, frozenset(row.events), row.active, row.created_at)
