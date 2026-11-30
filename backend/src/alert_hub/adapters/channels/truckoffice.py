"""Канал TruckOffice: уведомление водителю в приложении с кнопками реакций (FR-33, FR-50; ТЗ 10.1).

Реакции TruckOffice присылает обратно через POST /api/v1/alerts/{id}/reactions своим ключом API
(identity_system = truckoffice, AGENTS 4, п. 21). Idempotency-Key — назначение: повтор не дублирует уведомление.
"""

import httpx

from alert_hub.adapters.channels.http_outcome import from_status_code, from_transport_error
from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.config_channels import TruckOfficeSettings
from alert_hub.domain.models.enums import Channel


class TruckOfficeChannel:
    """Реализация NotificationChannel через REST TruckOffice."""

    channel = Channel.TRUCKOFFICE
    needs_reaction_link = False

    def __init__(self, settings: TruckOfficeSettings, client: httpx.AsyncClient) -> None:
        self._url = f"{settings.base_url}/notifications"
        self._api_key = settings.api_key
        self._client = client

    async def send(self, notification: Notification) -> DeliveryResult:
        """Адрес — ID водителя в TruckOffice из ExternalIdentity."""
        body = {
            "driver_id": notification.address,
            "alert_id": str(notification.alert_id),
            "assignment_id": str(notification.assignment_id),
            "title": notification.subject,
            "text": notification.text,
            "reactions": [reaction.value for reaction in notification.reactions],
        }
        headers = {"X-Api-Key": self._api_key, "Idempotency-Key": f"alerthub-{notification.assignment_id}"}
        try:
            response = await self._client.post(self._url, json=body, headers=headers)
        except httpx.HTTPError as error:
            return from_transport_error(error)
        return from_status_code(response.status_code)
