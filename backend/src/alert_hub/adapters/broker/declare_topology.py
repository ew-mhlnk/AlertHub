"""Объявление топологии в RabbitMQ. Операция идемпотентна: повторный запуск ничего не ломает."""

import aio_pika
import structlog
from aio_pika.abc import AbstractChannel

from alert_hub.adapters.broker.topology import (
    DEAD_LETTER_EXCHANGE,
    DEAD_LETTER_QUEUE,
    DELIVERY_LIMIT,
    QUEUE_BINDINGS,
)

logger = structlog.get_logger(__name__)


async def declare_topology(rabbitmq_url: str) -> None:
    """Создаёт exchanges, quorum-очереди с DLX и DLQ, если их ещё нет."""
    connection = await aio_pika.connect_robust(rabbitmq_url, timeout=10)
    async with connection:
        channel = await connection.channel()
        await _declare_dead_letter(channel)
        for binding in QUEUE_BINDINGS:
            exchange = await channel.declare_exchange(binding.exchange, aio_pika.ExchangeType.TOPIC, durable=True)
            queue = await channel.declare_queue(
                binding.queue,
                durable=True,
                arguments={
                    "x-queue-type": "quorum",
                    "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
                    "x-delivery-limit": DELIVERY_LIMIT,
                },
            )
            for routing_key in binding.routing_keys:
                await queue.bind(exchange, routing_key=routing_key)
    logger.info("broker_topology_declared", queues=[binding.queue for binding in QUEUE_BINDINGS])


async def _declare_dead_letter(channel: AbstractChannel) -> None:
    # DLQ тоже quorum: сообщения, которые не удалось обработать, не должны теряться при падении узла.
    exchange = await channel.declare_exchange(DEAD_LETTER_EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True)
    queue = await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True, arguments={"x-queue-type": "quorum"})
    await queue.bind(exchange)
