"""Каналы доставки в консоли: состояние и тестовая отправка сотруднику (FR-50…FR-52)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.console import ChannelListBody, ChannelTestBody, TestResultBody, channel_body
from alert_hub.api.v1.routers.console_access import console
from alert_hub.application.ports.callers import Caller
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus

router = APIRouter(prefix="/api/v1", tags=["channels"])


@router.get("/channels", response_model=ChannelListBody, operation_id="listChannels")
async def list_channels(
    request: Request, _caller: Annotated[Caller, Depends(require_access("listChannels"))]
) -> ChannelListBody:
    """Каналы: подключён ли на сервере и сколько доставлено и не доставлено за 24 часа."""
    return ChannelListBody(items=[channel_body(state) for state in await console(request).list_channels.execute()])


@router.post("/channels/{channel}/test", response_model=TestResultBody, operation_id="sendTestNotification")
async def send_test_notification(
    channel: Channel,
    body: ChannelTestBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("sendTestNotification"))],
) -> TestResultBody:
    """Отправляет сотруднику тестовое сообщение сразу и возвращает итог."""
    result = await console(request).test_channel.execute(channel, body.employee_id, caller.actor)
    return TestResultBody(delivered=result.status is DeliveryStatus.DELIVERED, error=result.error)
