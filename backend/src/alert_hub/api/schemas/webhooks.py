"""HTTP-схемы подписок webhooks: WebhookSubscription* (contracts/openapi.yaml)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from alert_hub.api.pagination import encode_cursor
from alert_hub.api.schemas.reactions import StrictBody
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.pages import Page
from alert_hub.application.ports.webhooks import WebhookSubscription

WebhookEventType = Literal["alert.created", "alert.reacted", "alert.escalated", "alert.resolved", "alert.auto_resolved"]


class WebhookSubscriptionCreateBody(StrictBody):
    """Новая подписка: https-адрес и типы событий."""

    url: str = Field(pattern=r"^https://", max_length=2048)
    events: list[WebhookEventType] = Field(min_length=1)


class WebhookSubscriptionBody(BaseModel):
    """Подписка без секрета."""

    id: UUID
    url: str
    events: list[str]
    active: bool
    created_at: UtcDateTime


class WebhookSubscriptionCreatedBody(WebhookSubscriptionBody):
    """Подписка и секрет подписи, который показывается один раз."""

    secret: str


class WebhookSubscriptionPageBody(BaseModel):
    """Страница подписок."""

    items: list[WebhookSubscriptionBody]
    next_cursor: str | None


def subscription_body(subscription: WebhookSubscription) -> WebhookSubscriptionBody:
    """Ответ WebhookSubscription."""
    return WebhookSubscriptionBody(id=subscription.id, url=subscription.url, events=sorted(subscription.events),
                                   active=subscription.active, created_at=subscription.created_at)  # fmt: skip


def subscription_page(page: Page[WebhookSubscription]) -> WebhookSubscriptionPageBody:
    """Ответ WebhookSubscriptionPage."""
    return WebhookSubscriptionPageBody(items=[subscription_body(item) for item in page.items],
                                       next_cursor=encode_cursor(page.next_cursor))  # fmt: skip
