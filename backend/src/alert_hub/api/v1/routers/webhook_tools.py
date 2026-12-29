"""Инструменты webhooks: журнал отправок подписки и тестовый запрос (ТЗ 7.2; AGENTS 4, п. 28)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.console import (
    TestResultBody,
    WebhookDeliveryListQuery,
    WebhookDeliveryPageBody,
    webhook_delivery_page,
)
from alert_hub.api.v1.routers.console_access import console
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.webhooks import WebhookSubscriptionNotFoundError

router = APIRouter(prefix="/api/v1/webhooks/subscriptions/{subscription_id}", tags=["webhooks"])


@router.get("/deliveries", response_model=WebhookDeliveryPageBody, operation_id="listWebhookDeliveries")
async def list_webhook_deliveries(
    subscription_id: UUID,
    query: Annotated[WebhookDeliveryListQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listWebhookDeliveries"))],
) -> WebhookDeliveryPageBody:
    """Отправки событий подписчику, новые первыми."""
    page = await console(request).webhook_deliveries.execute(subscription_id, query.page())
    return webhook_delivery_page(page)


@router.post("/test", response_model=TestResultBody, operation_id="testWebhookSubscription")
async def test_webhook_subscription(
    subscription_id: UUID,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("testWebhookSubscription"))],
) -> TestResultBody:
    """Подписанный ping (event_type = ping, заголовок X-AlertHub-Test: 1) и ответ подписчика."""
    service = console(request).test_webhook
    if service is None:
        raise WebhookSubscriptionNotFoundError("Webhooks выключены на сервере")
    result = await service.execute(subscription_id, caller.actor)
    return TestResultBody(delivered=result.delivered, status_code=result.status_code, error=result.error)
