"""Подписка на события алертов: POST /api/v1/webhooks/subscriptions (ТЗ 7.2; AGENTS 3, п. 8; 9.4).

Адрес проверяется на SSRF до записи. Секрет подписи создаётся здесь, показывается один раз,
в БД хранится зашифрованным (D-3). Действие — в AuditLog.
"""

import secrets
from dataclasses import dataclass

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.webhooks import (
    NewWebhookSubscription,
    SecretCipher,
    WebhookSubscription,
    WebhookUrlGuard,
)
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)

SECRET_PREFIX = "whsec_"
SECRET_BYTES = 32


@dataclass(frozen=True, slots=True)
class CreatedSubscription:
    """Подписка и секрет подписи (больше нигде в открытом виде не хранится)."""

    subscription: WebhookSubscription
    secret: str


class CreateWebhookSubscription:
    """Проверяет адрес, шифрует секрет, заводит подписку и пишет AuditLog."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory, cipher: SecretCipher, guard: WebhookUrlGuard) -> None:
        self._unit_of_work = unit_of_work
        self._cipher = cipher
        self._guard = guard

    async def execute(self, subscription: NewWebhookSubscription, actor: Actor) -> CreatedSubscription:
        """Небезопасный адрес — UnsafeWebhookUrlError (422)."""
        await self._guard.check(subscription.url)
        secret = SECRET_PREFIX + secrets.token_urlsafe(SECRET_BYTES)
        async with self._unit_of_work() as store:
            created = await store.webhooks.create(subscription, self._cipher.encrypt(secret))
            details = (("url", created.url), ("events", ",".join(sorted(created.events))))
            await store.audit.append(AuditRecord(actor, "webhook.subscribed", "webhook_subscription",
                                                 str(created.id), None, details))  # fmt: skip
            await store.commit()
        logger.info("webhook_subscribed", subscription_id=str(created.id), events=sorted(created.events))
        return CreatedSubscription(created, secret)
