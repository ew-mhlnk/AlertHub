"""Отключение подписки: DELETE /api/v1/webhooks/subscriptions/{id} (ТЗ 7.2). Действие — в AuditLog."""

from uuid import UUID

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.webhooks import WebhookSubscriptionNotFoundError
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


class DeactivateWebhookSubscription:
    """Отключает подписку: новые события ей не отправляются, начатые повторы завершаются без отправки."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, subscription_id: UUID, actor: Actor) -> None:
        """Нет подписки — WebhookSubscriptionNotFoundError (404)."""
        async with self._unit_of_work() as store:
            if not await store.webhooks.deactivate(subscription_id):
                raise WebhookSubscriptionNotFoundError("Подписка не найдена")
            await store.audit.append(AuditRecord(actor, "webhook.unsubscribed", "webhook_subscription",
                                                 str(subscription_id)))  # fmt: skip
            await store.commit()
        logger.info("webhook_unsubscribed", subscription_id=str(subscription_id))
