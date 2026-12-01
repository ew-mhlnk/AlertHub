"""Подписки webhooks: /api/v1/webhooks/subscriptions (ТЗ 7.2; AGENTS 4, п. 28; 9.4). Изменения — в AuditLog."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.list_queries import PageQuery
from alert_hub.api.schemas.webhooks import (
    WebhookSubscriptionCreateBody,
    WebhookSubscriptionCreatedBody,
    WebhookSubscriptionPageBody,
    subscription_body,
    subscription_page,
)
from alert_hub.api.services import ApiServices, WebhookServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.webhooks import NewWebhookSubscription
from alert_hub.domain.journal.timeline import ActorType

router = APIRouter(prefix="/api/v1", tags=["webhooks"])


@router.get("/webhooks/subscriptions", response_model=WebhookSubscriptionPageBody,
            operation_id="listWebhookSubscriptions")  # fmt: skip
async def list_subscriptions(
    query: Annotated[PageQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listWebhookSubscriptions"))],
) -> WebhookSubscriptionPageBody:
    """Подписки от новых к старым, без секретов."""
    return subscription_page(await webhooks(request).list_subscriptions.execute(query.page()))


@router.post("/webhooks/subscriptions", response_model=WebhookSubscriptionCreatedBody, status_code=201,
             operation_id="createWebhookSubscription")  # fmt: skip
async def create_subscription(
    body: WebhookSubscriptionCreateBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("createWebhookSubscription"))],
) -> WebhookSubscriptionCreatedBody:
    """Проверяет адрес на SSRF и выдаёт секрет подписи (показывается один раз)."""
    actor = caller.actor
    api_client_id = UUID(actor.id) if actor.type is ActorType.API_CLIENT and actor.id else None
    new = NewWebhookSubscription(body.url, frozenset(body.events), api_client_id, f"{actor.type.value}:{actor.id}")
    created = await webhooks(request).create_subscription.execute(new, actor)
    return WebhookSubscriptionCreatedBody(**subscription_body(created.subscription).model_dump(), secret=created.secret)


@router.delete("/webhooks/subscriptions/{subscription_id}", status_code=204,
               operation_id="deleteWebhookSubscription")  # fmt: skip
async def delete_subscription(
    subscription_id: UUID,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("deleteWebhookSubscription"))],
) -> Response:
    """Отключает подписку: новые события ей больше не отправляются."""
    await webhooks(request).deactivate_subscription.execute(subscription_id, caller.actor)
    return Response(status_code=204)


def webhooks(request: Request) -> WebhookServices:
    """Сценарии подписок из состояния приложения (роутер подключается только вместе с ними)."""
    services: ApiServices = request.app.state.services
    if services.admin is None or services.admin.webhooks is None:
        raise RuntimeError("Webhooks не настроены")
    return services.admin.webhooks
