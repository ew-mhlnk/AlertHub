"""RabbitMQ как источник метрик: длина очередей и число потребителей (NFR-8; AGENTS 4, п. 32).

Очереди проверяются пассивным объявлением: оно ничего не создаёт и не меняет, а отсутствующая очередь —
ошибка источника (значит, топология не объявлена). Канал открывается на каждый опрос и сразу закрывается.
"""

from collections.abc import Sequence

import aio_pika
from aio_pika.abc import AbstractRobustConnection

from alert_hub.adapters.broker.topology import (
    DEAD_LETTER_QUEUE,
    PFT_HEARTBEAT_QUEUE,
    PFT_TELEMETRY_QUEUE,
    TMS_EVENTS_QUEUE,
)
from alert_hub.application.ports.metrics import MetricSample

WATCHED_QUEUES = (PFT_TELEMETRY_QUEUE, PFT_HEARTBEAT_QUEUE, TMS_EVENTS_QUEUE, DEAD_LETTER_QUEUE)


class RabbitQueueMetrics:
    """Реализация MetricsSource для RabbitMQ."""

    source_name = "rabbitmq"

    def __init__(self, rabbitmq_url: str) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._connection: AbstractRobustConnection | None = None

    async def collect(self) -> Sequence[MetricSample]:
        """Сообщений в очереди и подключённых потребителей по каждой очереди Alert Hub."""
        if self._connection is None:
            self._connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=5)
        samples: list[MetricSample] = []
        async with self._connection.channel() as channel:
            for name in WATCHED_QUEUES:
                result = (await channel.declare_queue(name, passive=True)).declaration_result
                labels = (("queue", name),)
                samples.append(MetricSample("alerthub_queue_messages", float(result.message_count or 0), labels))
                samples.append(MetricSample("alerthub_queue_consumers", float(result.consumer_count or 0), labels))
        return samples

    async def close(self) -> None:
        """Закрывает соединение при остановке API."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
