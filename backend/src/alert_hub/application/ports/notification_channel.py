"""Порт канала доставки (ТЗ 3.3, FR-50…FR-53). Новый канал — один новый класс с этим интерфейсом."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from alert_hub.domain.alerts.statuses import Reaction
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus


@dataclass(frozen=True, slots=True)
class Notification:
    """Готовое к отправке уведомление. Текст уже построен по шаблону (FR-53), время — в локальной зоне (NFR-6).

    reactions — кнопки реакций, которые канал может показать (Telegram, Viber, TruckOffice, FR-33);
    reaction_url — одноразовая ссылка для каналов без кнопок (Mail, FR-34).
    """

    alert_id: UUID
    assignment_id: UUID
    address: str
    subject: str
    text: str
    reaction_url: str | None = None
    reactions: tuple[Reaction, ...] = ()


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    """Итог попытки отправки — пишется в журнал доставки Delivery (FR-52).

    error — короткая причина без персональных данных и без текста ответа внешней системы целиком.
    """

    status: DeliveryStatus
    error: str | None = None


class NotificationChannel(Protocol):
    """Канал доставки уведомлений."""

    @property
    def channel(self) -> Channel:
        """Какой канал реализует класс."""
        ...

    @property
    def needs_reaction_link(self) -> bool:
        """True — у канала нет кнопок, реакция по одноразовой ссылке (Mail, Viber без бота; FR-33, FR-34)."""
        ...

    async def send(self, notification: Notification) -> DeliveryResult:
        """Отправляет уведомление. Исключения наружу не бросает — ошибка возвращается в результате."""
        ...
