"""Канал «Личный кабинет»: алерт показывает страница сотрудника в веб-TMS (D-17).

Отправлять ничего не нужно: страница сама читает GET /employees/{id}/alerts, а назначение уже в БД.
«Доставлено» означает «видно в кабинете», открыл ли его человек — отдельная отметка opened_at.
"""

from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus


class CabinetChannel:
    """Реализация NotificationChannel без внешней системы."""

    channel = Channel.CABINET
    needs_reaction_link = False

    async def send(self, notification: Notification) -> DeliveryResult:
        """Алерт виден в кабинете с момента назначения."""
        return DeliveryResult(DeliveryStatus.DELIVERED)
