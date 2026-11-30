"""Публикация в RabbitMQ так, как требует ТЗ 5.1: persistent-сообщения и publisher confirms."""

import json

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractRobustConnection


class ConfirmedPublisher:
    """Держит соединение с брокером и публикует JSON в topic exchange с подтверждением."""

    def __init__(self, rabbitmq_url: str, exchange_name: str) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._exchange_name = exchange_name
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None

    async def connect(self) -> None:
        """Подключается (с повторами внутри connect_robust) и объявляет exchange."""
        self._connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=10)
        channel = await self._connection.channel(publisher_confirms=True)
        self._exchange = await channel.declare_exchange(self._exchange_name, aio_pika.ExchangeType.TOPIC, durable=True)

    async def publish(self, routing_key: str, body: dict[str, object]) -> None:
        """Публикует сообщение и ждёт подтверждения брокера."""
        if self._exchange is None:
            raise RuntimeError("publisher не подключён")
        message = aio_pika.Message(
            json.dumps(body).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        await self._exchange.publish(message, routing_key=routing_key)

    async def close(self) -> None:
        """Закрывает соединение."""
        if self._connection is not None:
            await self._connection.close()
