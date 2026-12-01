"""Повтор сообщения из dlq_messages: публикация обратно в его exchange (AGENTS 4, п. 29; NFR-1).

Публикация persistent, с подтверждением брокера (publisher confirms) и mandatory: если ни одна очередь
сообщение не приняла, это ошибка, а не тихая потеря. Потребитель отсекает дубль по message_id (NFR-2).
"""

import aio_pika
import structlog
from aio_pika.abc import AbstractRobustConnection

from alert_hub.adapters.broker.topology import PFT_TELEMETRY_EXCHANGE, QUEUE_BINDINGS, TMS_EVENTS_EXCHANGE
from alert_hub.application.ports.admin import DlqRecord, DlqReplayUnsupportedError

logger = structlog.get_logger(__name__)

BROKER_SOURCE_PREFIX = "rabbitmq:"
SOURCE_EXCHANGES = {"pft": PFT_TELEMETRY_EXCHANGE, "tms": TMS_EVENTS_EXCHANGE}
"""Источник в dlq_messages → exchange, из которого сообщение пришло (см. RejectMessage и consumer DLQ)."""
REPLAY_HEADER = "x-alerthub-replayed-from"


def exchange_for(source: str) -> str:
    """Exchange сообщения по полю source; неизвестный источник — DlqReplayUnsupportedError."""
    if source in SOURCE_EXCHANGES:
        return SOURCE_EXCHANGES[source]
    queue = source.removeprefix(BROKER_SOURCE_PREFIX)
    for binding in QUEUE_BINDINGS:
        if source.startswith(BROKER_SOURCE_PREFIX) and binding.queue == queue:
            return binding.exchange
    raise DlqReplayUnsupportedError(f"Не знаю, куда вернуть сообщение источника {source}: его можно только выбросить")


class RabbitDlqReplayer:
    """Реализация DeadLetterReplayer. Соединение открывается при первом повторе и живёт до остановки API."""

    def __init__(self, rabbitmq_url: str) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._connection: AbstractRobustConnection | None = None

    async def replay(self, record: DlqRecord) -> None:
        """Публикует сырое тело с тем же routing key и message_id."""
        exchange_name = exchange_for(record.source)
        connection = await self._connect()
        async with connection.channel(publisher_confirms=True) as channel:
            exchange = await channel.get_exchange(exchange_name, ensure=True)
            message = aio_pika.Message(
                record.body,
                message_id=record.message_id,
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                headers={REPLAY_HEADER: str(record.id)},
            )
            await exchange.publish(message, routing_key=record.routing_key, mandatory=True)
        logger.info("dlq_message_replayed", dlq_message_id=str(record.id), exchange=exchange_name)

    async def close(self) -> None:
        """Закрывает соединение при остановке API."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None

    async def _connect(self) -> AbstractRobustConnection:
        if self._connection is None:
            self._connection = await aio_pika.connect_robust(self._rabbitmq_url, timeout=10)
        return self._connection
