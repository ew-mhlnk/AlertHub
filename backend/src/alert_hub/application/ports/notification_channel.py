"""Порт канала доставки (ТЗ 3.3, FR-50…FR-53). Новый канал — один новый класс с этим интерфейсом."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.domain.models.enums import Channel


@dataclass(frozen=True, slots=True)
class Notification:
    """Готовое к отправке уведомление. Текст уже построен по шаблону (FR-53), время — в локальной зоне (NFR-6)."""

    assignment_id: UUID
    address: str
    subject: str
    text: str
    reaction_url: str | None = None


class DeliveryResultKind(StrEnum):
    """Итог попытки: доставлено, временная ошибка (повторить по FR-51) или постоянная ошибка."""

    DELIVERED = "delivered"
    TEMPORARY_FAILURE = "temporary_failure"
    PERMANENT_FAILURE = "permanent_failure"


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    """Итог попытки отправки — пишется в журнал доставки Delivery (FR-52)."""

    kind: DeliveryResultKind
    error: str | None = None


class NotificationChannel(Protocol):
    """Канал доставки уведомлений."""

    @property
    def channel(self) -> Channel:
        """Какой канал реализует класс."""
        ...

    async def send(self, notification: Notification) -> DeliveryResult:
        """Отправляет уведомление. Исключения наружу не бросает — ошибка возвращается в результате."""
        ...
