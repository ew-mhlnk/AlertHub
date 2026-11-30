"""Канал Viber: сообщение боту с кнопками и одноразовой ссылкой реакции (FR-33, FR-34, FR-50).

Viber отвечает HTTP 200 и кодом в теле: 0 — успех; 5 и 6 (получатель не зарегистрирован или отписался) —
постоянная ошибка; прочие коды — временная. Нажатия кнопок приходят на /api/v1/integrations/viber/callback.
"""

import httpx

from alert_hub.adapters.channels.http_outcome import DELIVERED, from_status_code, from_transport_error
from alert_hub.adapters.channels.reaction_buttons import buttons_for
from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.config_channels import BotSettings
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus

RECEIVER_GONE = frozenset({5, 6})
SENDER_NAME = "Alert Hub"


class ViberChannel:
    """Реализация NotificationChannel через Viber REST Bot API send_message."""

    channel = Channel.VIBER
    needs_reaction_link = True

    def __init__(self, settings: BotSettings, client: httpx.AsyncClient) -> None:
        self._url = f"{settings.api_base}/send_message"
        self._headers = {"X-Viber-Auth-Token": settings.token}
        self._client = client

    async def send(self, notification: Notification) -> DeliveryResult:
        """Отправляет текст (со ссылкой из шаблона) и клавиатуру реакций."""
        body: dict[str, object] = {
            "receiver": notification.address,
            "type": "text",
            "sender": {"name": SENDER_NAME},
            "text": notification.text,
        }
        buttons = buttons_for(notification.reactions, notification.assignment_id)
        if buttons:
            body["keyboard"] = {"Type": "keyboard", "Buttons": [
                {"ActionType": "reply", "ActionBody": data, "Text": label, "Columns": 6, "Rows": 1}
                for label, data in buttons
            ]}  # fmt: skip
        try:
            response = await self._client.post(self._url, json=body, headers=self._headers)
        except httpx.HTTPError as error:
            return from_transport_error(error)
        if response.status_code != httpx.codes.OK:
            return from_status_code(response.status_code)
        return _from_viber_status(response)


def _from_viber_status(response: httpx.Response) -> DeliveryResult:
    try:
        status = int(response.json().get("status", -1))
    except (ValueError, AttributeError, TypeError):
        return DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, "viber_bad_response")
    if status == 0:
        return DELIVERED
    kind = DeliveryStatus.PERMANENT_FAILURE if status in RECEIVER_GONE else DeliveryStatus.TEMPORARY_FAILURE
    return DeliveryResult(kind, f"viber_{status}")
