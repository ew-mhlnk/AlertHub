"""Consumer очереди pft.telemetry: ack только после коммита, битое — в DLQ (ТЗ 5.2, 5.3; NFR-1; AGENTS 3, пп. 3, 4).

Сообщения обрабатываются по одному и по порядку: так у одного трекера seq почти всегда идут подряд,
и ложных «пропусков» из-за параллельной обработки не бывает. Масштабирование — числом реплик воркера.
"""

import asyncio
from collections.abc import Awaitable, Callable

import aio_pika
import structlog
from aio_pika.abc import AbstractIncomingMessage, AbstractQueueIterator

from alert_hub.adapters.observability.trace import TRACE_ID_HEADER, bind_trace_id, new_trace_id
from alert_hub.application.ports.telemetry import RawTelemetry
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome

logger = structlog.get_logger(__name__)

TelemetryHandler = Callable[[RawTelemetry], Awaitable[IngestionOutcome]]
MAX_REQUEUE_PAUSE_SEC = 30.0


class TelemetryConsumer:
    """Читает очередь и передаёт каждое сообщение в ProcessTelemetry."""

    def __init__(self, rabbitmq_url: str, queue_name: str, handler: TelemetryHandler, prefetch: int) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._queue_name = queue_name
        self._handler = handler
        self._prefetch = prefetch

    async def run(self, stop: asyncio.Event) -> None:
        """Работает до stop. Начатое сообщение дорабатывается, невзятые возвращаются в очередь (AGENTS 9.3)."""
        connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=10)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=self._prefetch)
            # Очередь объявляет broker-setup (declare_topology): здесь только проверяем, что она есть.
            queue = await channel.get_queue(self._queue_name, ensure=True)
            iterator = queue.iterator()
            closer = asyncio.create_task(_close_when_stopped(stop, iterator))
            logger.info("telemetry_consumer_started", queue=self._queue_name)
            try:
                async with iterator:
                    async for message in iterator:
                        await self._handle(message)
            finally:
                closer.cancel()
        logger.info("telemetry_consumer_stopped", queue=self._queue_name)

    async def _handle(self, message: AbstractIncomingMessage) -> None:
        trace_id = message.headers.get(TRACE_ID_HEADER)
        bind_trace_id(trace_id if isinstance(trace_id, str) and trace_id else new_trace_id())
        raw = RawTelemetry(routing_key=message.routing_key or "", body=message.body)
        try:
            outcome = await self._handler(raw)
        except Exception:  # временный сбой (БД недоступна и т. п.): повтор, после лимита брокер отправит в DLQ
            logger.exception("telemetry_processing_failed", routing_key=raw.routing_key)
            await asyncio.sleep(_requeue_pause(message))
            await message.nack(requeue=True)
            return
        if outcome is IngestionOutcome.REJECTED:
            await message.reject(requeue=False)
            return
        await message.ack()


async def _close_when_stopped(stop: asyncio.Event, iterator: AbstractQueueIterator) -> None:
    await stop.wait()
    await iterator.close()


def _requeue_pause(message: AbstractIncomingMessage) -> float:
    # Пауза растёт с номером доставки: при долгом сбое БД сообщения не «сгорают» в DLQ за секунды.
    delivery_count = message.headers.get("x-delivery-count")
    attempt = delivery_count if isinstance(delivery_count, int) else 0
    return float(min(2**attempt, MAX_REQUEUE_PAUSE_SEC))
