"""Consumer очереди RabbitMQ: ack только после коммита, битое — в DLQ (ТЗ 5.2, 5.3; NFR-1; AGENTS 3, пп. 3, 4).

Сообщения одного трекера обрабатываются по одному и по порядку: так seq идут подряд, и ложных «пропусков»
из-за параллельной обработки не бывает. Разные трекеры идут параллельно по «полосам» (lanes): полоса выбирается
по unit_id, сообщения без unit_id (события TMS, heartbeat, DLQ) — все в одну полосу, по порядку. Иначе один
воркер упирается в задержку запросов к БД и не держит NFR-3 (AGENTS 4, п. 30). Дальше — числом реплик воркера.

Сбой PostgreSQL — не вина сообщения (AGENTS 11.3): пока БД недоступна, сообщение остаётся невзятым (без nack),
consumer ждёт БД и обрабатывает его заново. Попытки x-delivery-limit тратятся только на ошибки самого сообщения,
поэтому долгий сбой БД не отправляет валидные сообщения в DLQ.

Обрыв связи с брокером (рестарт узла) закрывает канал: ack/nack по нему уже невозможен, но и не нужен —
неподтверждённое сообщение брокер отдаст заново, а повтор отсечёт processed_messages (NFR-2). Consumer
при этом не падает, а robust-соединение переподключается и продолжает чтение (AGENTS 4, п. 30).
"""

import asyncio
import contextlib
import json
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import aio_pika
import structlog
from aio_pika.abc import AbstractIncomingMessage, AbstractQueueIterator
from aio_pika.exceptions import AMQPError, ChannelInvalidStateError

from alert_hub.adapters.observability.trace import TRACE_ID_HEADER, bind_trace_id, new_trace_id
from alert_hub.application.ports.health import HealthProbe
from alert_hub.application.ports.telemetry import RawTelemetry
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome

logger = structlog.get_logger(__name__)

MessageHandler = Callable[[AbstractIncomingMessage], Awaitable[IngestionOutcome]]
TelemetryHandler = Callable[[RawTelemetry], Awaitable[IngestionOutcome]]
MAX_REQUEUE_PAUSE_SEC = 30.0
DATABASE_RECHECK_SEC = 5.0
SETTLE_TIMEOUT_SEC = 10.0


@dataclass(frozen=True, slots=True)
class ConsumerLimits:
    """prefetch — сколько неподтверждённых сообщений держит consumer; lanes — сколько трекеров параллельно."""

    prefetch: int
    lanes: int = 1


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

    def __init__(self, rabbitmq_url: str, target: QueueTarget, limits: ConsumerLimits, database: HealthProbe) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._target = target
        self._limits = limits
        self._database = database

    async def run(self, stop: asyncio.Event) -> None:
        """Работает до stop. Начатое сообщение дорабатывается, невзятые возвращаются в очередь (AGENTS 9.3)."""
        connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=10)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=self._limits.prefetch)
            # Очередь объявляет broker-setup (declare_topology): здесь только проверяем, что она есть.
            queue = await channel.get_queue(self._target.queue_name, ensure=True)
            iterator = queue.iterator()
            closer = asyncio.create_task(_close_when_stopped(stop, iterator))
            logger.info("queue_consumer_started", queue=self._target.queue_name, lanes=self._limits.lanes)
            try:
                await self._dispatch(iterator, stop)
            finally:
                closer.cancel()
        logger.info("queue_consumer_stopped", queue=self._target.queue_name)

    async def _dispatch(self, iterator: AbstractQueueIterator, stop: asyncio.Event) -> None:
        lanes: list[asyncio.Queue[AbstractIncomingMessage | None]] = [
            asyncio.Queue() for _lane in range(self._limits.lanes)
        ]
        async with asyncio.TaskGroup() as group:
            for lane in lanes:
                group.create_task(self._drain(lane, stop))
            try:
                async with iterator:
                    async for message in iterator:
                        lanes[_lane_of(message, len(lanes))].put_nowait(message)
            finally:
                for lane in lanes:
                    lane.put_nowait(None)

    async def _drain(self, lane: "asyncio.Queue[AbstractIncomingMessage | None]", stop: asyncio.Event) -> None:
        # После stop взятые, но не начатые сообщения не подтверждаются: брокер вернёт их в очередь (AGENTS 9.3).
        while (message := await lane.get()) is not None:
            if not stop.is_set():
                await self._handle(message, stop)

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
                    await self._settle(self._retry_later(message))
                    return
        if outcome is IngestionOutcome.REJECTED:
            await self._settle(message.reject(requeue=False))
            return
        await self._settle(message.ack())

    async def _settle(self, settlement: Awaitable[None]) -> None:
        # Таймаут: подтверждение по каналу, который как раз рвётся, может не завершиться никогда.
        try:
            await asyncio.wait_for(settlement, timeout=SETTLE_TIMEOUT_SEC)
        except (AMQPError, ChannelInvalidStateError, TimeoutError):
            logger.warning("message_settle_skipped_channel_closed", queue=self._target.queue_name)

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


def _lane_of(message: AbstractIncomingMessage, lanes: int) -> int:
    if lanes == 1:
        return 0
    try:
        unit_id = json.loads(message.body).get("unit_id")
    except (ValueError, AttributeError):
        return 0
    return zlib.crc32(unit_id.encode()) % lanes if isinstance(unit_id, str) else 0


def _requeue_pause(message: AbstractIncomingMessage) -> float:
    # Пауза растёт с номером доставки: повторы ошибочного сообщения не крутятся вхолостую.
    delivery_count = message.headers.get("x-delivery-count")
    attempt = delivery_count if isinstance(delivery_count, int) else 0
    return float(min(2**attempt, MAX_REQUEUE_PAUSE_SEC))
