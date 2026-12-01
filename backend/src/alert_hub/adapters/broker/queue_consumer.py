"""Consumer очереди RabbitMQ: ack только после коммита, битое — в DLQ (ТЗ 5.2, 5.3; NFR-1; AGENTS 3, пп. 3, 4).

Сообщения обрабатываются по одному и по порядку: так у одного трекера seq почти всегда идут подряд,
и ложных «пропусков» из-за параллельной обработки не бывает. Масштабирование — числом реплик воркера.

Сбой PostgreSQL — не вина сообщения (AGENTS 11.3): пока БД недоступна, сообщение остаётся невзятым (без nack),
consumer ждёт БД и обрабатывает его заново. Попытки x-delivery-limit тратятся только на ошибки самого сообщения,
поэтому долгий сбой БД не отправляет валидные сообщения в DLQ.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import aio_pika
import structlog
from aio_pika.abc import AbstractIncomingMessage, AbstractQueueIterator

from alert_hub.adapters.observability.trace import TRACE_ID_HEADER, bind_trace_id, new_trace_id
from alert_hub.application.ports.health import HealthProbe
from alert_hub.application.ports.telemetry import RawTelemetry
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome

logger = structlog.get_logger(__name__)

MessageHandler = Callable[[AbstractIncomingMessage], Awaitable[IngestionOutcome]]
TelemetryHandler = Callable[[RawTelemetry], Awaitable[IngestionOutcome]]
MAX_REQUEUE_PAUSE_SEC = 30.0
DATABASE_RECHECK_SEC = 5.0


@dataclass(frozen=True, slots=True)
class QueueTarget:
    """Какую очередь читать и чем обрабатывать сообщение."""

    queue_name: str
    handler: MessageHandler


def telemetry_target(queue_name: str, handler: TelemetryHandler) -> QueueTarget:
    """Очередь, сообщения которой разбирает сценарий по routing key и телу (телеметрия, TMS, heartbeat)."""

    async def handle(message: AbstractIncomingMessage) -> IngestionOutcome:
        return await handler(RawTelemetry(routing_key=message.routing_key or "", body=message.body))

    return QueueTarget(queue_name, handle)


class QueueConsumer:
    """Читает очередь и передаёт каждое сообщение обработчику."""

    def __init__(self, rabbitmq_url: str, target: QueueTarget, prefetch: int, database: HealthProbe) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._target = target
        self._prefetch = prefetch
        self._database = database

    async def run(self, stop: asyncio.Event) -> None:
        """Работает до stop. Начатое сообщение дорабатывается, невзятые возвращаются в очередь (AGENTS 9.3)."""
        connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=10)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=self._prefetch)
            # Очередь объявляет broker-setup (declare_topology): здесь только проверяем, что она есть.
            queue = await channel.get_queue(self._target.queue_name, ensure=True)
            iterator = queue.iterator()
            closer = asyncio.create_task(_close_when_stopped(stop, iterator))
            logger.info("queue_consumer_started", queue=self._target.queue_name)
            try:
                async with iterator:
                    async for message in iterator:
                        await self._handle(message, stop)
            finally:
                closer.cancel()
        logger.info("queue_consumer_stopped", queue=self._target.queue_name)

    async def _handle(self, message: AbstractIncomingMessage, stop: asyncio.Event) -> None:
        trace_id = message.headers.get(TRACE_ID_HEADER)
        bind_trace_id(trace_id if isinstance(trace_id, str) and trace_id else new_trace_id())
        while True:
            try:
                outcome = await self._target.handler(message)
                break
            except Exception:
                logger.exception("message_processing_failed", queue=self._target.queue_name)
                if not await self._database_down() or not await self._wait_for_database(stop):
                    await self._retry_later(message)
                    return
        if outcome is IngestionOutcome.REJECTED:
            await message.reject(requeue=False)
            return
        await message.ack()

    async def _database_down(self) -> bool:
        try:
            await self._database.check()
        except Exception:
            return True
        return False

    async def _wait_for_database(self, stop: asyncio.Event) -> bool:
        # Выборка стоит: следующее сообщение не берётся, пока не обработано текущее (AGENTS 11.3).
        logger.warning("queue_consumer_paused_database_down", queue=self._target.queue_name)
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=DATABASE_RECHECK_SEC)
            if not await self._database_down():
                logger.info("queue_consumer_resumed", queue=self._target.queue_name)
                return True
        return False

    async def _retry_later(self, message: AbstractIncomingMessage) -> None:
        # Ошибка самого сообщения (или остановка воркера): повтор, после лимита брокер отправит его в DLQ.
        await asyncio.sleep(_requeue_pause(message))
        await message.nack(requeue=True)


async def _close_when_stopped(stop: asyncio.Event, iterator: AbstractQueueIterator) -> None:
    await stop.wait()
    await iterator.close()


def _requeue_pause(message: AbstractIncomingMessage) -> float:
    # Пауза растёт с номером доставки: повторы ошибочного сообщения не крутятся вхолостую.
    delivery_count = message.headers.get("x-delivery-count")
    attempt = delivery_count if isinstance(delivery_count, int) else 0
    return float(min(2**attempt, MAX_REQUEUE_PAUSE_SEC))
