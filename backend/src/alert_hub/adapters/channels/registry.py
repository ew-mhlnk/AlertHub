"""Сборка подключённых каналов по настройкам (FR-50; ТЗ 3.3: новый канал — один новый класс и строка здесь)."""

from collections.abc import Mapping

import httpx

from alert_hub.adapters.channels.mail import MailChannel
from alert_hub.adapters.channels.telegram import TelegramChannel
from alert_hub.adapters.channels.truckoffice import TruckOfficeChannel
from alert_hub.adapters.channels.viber import ViberChannel
from alert_hub.application.ports.notification_channel import NotificationChannel
from alert_hub.config_channels import ChannelSettings
from alert_hub.domain.models.enums import Channel


def build_channels(settings: ChannelSettings, client: httpx.AsyncClient) -> Mapping[Channel, NotificationChannel]:
    """Только настроенные каналы; остальные дают channel_not_configured и резервный канал (FR-51)."""
    channels: dict[Channel, NotificationChannel] = {}
    if settings.mail is not None:
        channels[Channel.MAIL] = MailChannel(settings.mail, settings.timeout_sec)
    if settings.telegram is not None:
        channels[Channel.TELEGRAM] = TelegramChannel(settings.telegram, client)
    if settings.viber is not None:
        channels[Channel.VIBER] = ViberChannel(settings.viber, client)
    if settings.truckoffice is not None:
        channels[Channel.TRUCKOFFICE] = TruckOfficeChannel(settings.truckoffice, client)
    return channels
