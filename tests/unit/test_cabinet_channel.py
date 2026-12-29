"""Канал «Личный кабинет»: доставлен всегда, но срочный алерт обязан дойти и другим каналом (D-17)."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import httpx

from alert_hub.adapters.channels.registry import build_channels
from alert_hub.application.ports.notification_channel import Notification
from alert_hub.config_channels import ChannelSettings
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.digest import DigestPolicy
from helpers.notification_fakes import NOTIFICATION_PARAMETERS, FixedNotificationParameters
from helpers.notification_stack import PERMANENT, NotificationScene

CABINET, TG, MAIL = Channel.CABINET, Channel.TELEGRAM, Channel.MAIL


def _scene() -> NotificationScene:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", tms="tms", telegram="tg")
    return scene


async def test_cabinet_needs_no_settings_and_always_delivers() -> None:
    async with httpx.AsyncClient() as client:
        channels = build_channels(ChannelSettings(None, None, None, None), client)
    notification = Notification(uuid4(), uuid4(), "tms-1", "Тема", "Текст")
    assert (await channels[CABINET].send(notification)).status is DeliveryStatus.DELIVERED
    assert not channels[CABINET].needs_reaction_link


async def test_alert_in_cabinet_is_notified() -> None:
    scene = _scene()
    scene.rule(CABINET)
    alert = await scene.open_alert()
    await scene.run_channel(CABINET)
    assert scene.alert(alert.id).status is AlertStatus.NOTIFIED


async def _after_telegram_failure(urgent: bool) -> list[str]:
    """Кабинет принял, Telegram отказал: какие задачи отправки остались."""
    scene = _scene()
    scene.rule(CABINET, TG, fallback=MAIL)
    await scene.open_alert(urgent=urgent)
    await scene.run_channel(CABINET)
    scene.channels[TG].results = [PERMANENT]
    await scene.run_channel(TG)
    return [job["channel"] for job in scene.pending_jobs()]


async def test_urgent_alert_goes_to_fallback_even_if_visible_in_cabinet() -> None:
    assert await _after_telegram_failure(urgent=True) == ["mail"]


async def test_ordinary_alert_is_satisfied_by_cabinet() -> None:
    assert await _after_telegram_failure(urgent=False) == []


async def test_cabinet_is_never_put_into_digest() -> None:
    scene = _scene()
    digest = DigestPolicy(timedelta(minutes=10), threshold=1)
    scene.parameters = FixedNotificationParameters(replace(NOTIFICATION_PARAMETERS, digest=digest))
    scene.rule(CABINET)
    for _ in range(3):
        await scene.open_alert()
    assert await scene.run_channel(CABINET) == 3
    assert [item.status for item in scene.notifications.deliveries] == [DeliveryStatus.DELIVERED] * 3
