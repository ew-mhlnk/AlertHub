"""Список подписок webhooks: GET /api/v1/webhooks/subscriptions (ТЗ 7.2)."""

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.application.ports.webhooks import WebhookSubscription


class ListWebhookSubscriptions:
    """Подписки от новых к старым, без секретов."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, page: PageRequest) -> Page[WebhookSubscription]:
        """Страница подписок."""
        async with self._unit_of_work() as store:
            return await store.webhooks.list_subscriptions(page)
