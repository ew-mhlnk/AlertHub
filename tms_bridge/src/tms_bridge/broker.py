"""Публикация в RabbitMQ: persistent-сообщения, подтверждение брокера, ошибка при потере маршрута (ТЗ 5.10; NFR-1)."""

import json
from types import TracebackType
from typing import Self

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection

from tms_bridge.events import BridgeEvent

EXCHANGE = "tms.events"
PUBLISH_TIMEOUT_SEC = 10.0


class RabbitPublisher:
    """Реализация EventPublisher. Используется как async context manager: соединение живёт, пока копия ведущая."""

    def __init__(self, rabbitmq_url: str) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None

    async def __aenter__(self) -> Self:
        self._connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=PUBLISH_TIMEOUT_SEC)
        # on_return_raises: если очереди Alert Hub ещё нет, брокер вернёт сообщение, и рейс уйдёт позже, а не пропадёт.
        channel = await self._connection.channel(publisher_confirms=True, on_return_raises=True)
        self._exchange = await channel.declare_exchange(EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True)
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        if self._connection is not None:
            await self._connection.close()

    async def publish(self, event: BridgeEvent) -> None:
        """Отправляет событие и ждёт подтверждения."""
        if self._exchange is None:
            raise RuntimeError("Публикация до подключения к брокеру")
        message = aio_pika.Message(
            json.dumps(event.body, ensure_ascii=False).encode(),
            content_type="application/json",
            message_id=event.body["message_id"],
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        await self._exchange.publish(message, event.routing_key, mandatory=True, timeout=PUBLISH_TIMEOUT_SEC)
