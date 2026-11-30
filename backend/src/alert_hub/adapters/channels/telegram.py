"""Канал Telegram: сообщение боту с кнопками реакций (FR-33, FR-50; AGENTS 4, п. 17).

Адрес — chat_id из ExternalIdentity. Нажатия кнопок приходят на POST /api/v1/integrations/telegram/updates.
"""

import httpx

from alert_hub.adapters.channels.http_outcome import from_status_code, from_transport_error
from alert_hub.adapters.channels.reaction_buttons import buttons_for
from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.config_channels import BotSettings
from alert_hub.domain.models.enums import Channel


class TelegramChannel:
    """Реализация NotificationChannel через Bot API sendMessage."""

    channel = Channel.TELEGRAM
    needs_reaction_link = False

    def __init__(self, settings: BotSettings, client: httpx.AsyncClient) -> None:
        self._url = f"{settings.api_base}/bot{settings.token}/sendMessage"
        self._client = client

    async def send(self, notification: Notification) -> DeliveryResult:
        """Отправляет текст; кнопка на каждую доступную реакцию — одна строка клавиатуры."""
        keyboard = [[{"text": label, "callback_data": data}]
                    for label, data in buttons_for(notification.reactions, notification.assignment_id)]  # fmt: skip
        body: dict[str, object] = {"chat_id": notification.address, "text": notification.text}
        if keyboard:
            body["reply_markup"] = {"inline_keyboard": keyboard}
        try:
            response = await self._client.post(self._url, json=body)
        except httpx.HTTPError as error:
            return from_transport_error(error)
        return from_status_code(response.status_code)
