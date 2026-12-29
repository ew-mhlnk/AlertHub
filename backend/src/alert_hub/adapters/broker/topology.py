"""Описание топологии RabbitMQ: exchanges, quorum-очереди и DLQ (ТЗ 5.2, 5.7; AGENTS 4, п. 27)."""

from dataclasses import dataclass

DEAD_LETTER_EXCHANGE = "alerthub.dlx"
DEAD_LETTER_QUEUE = "alerthub.dlq"
DELIVERY_LIMIT = 5
"""Сколько раз брокер повторит доставку сообщения, прежде чем отправить его в DLQ (NFR-1, AGENTS 9.3)."""


@dataclass(frozen=True, slots=True)
class QueueBinding:
    """Очередь Alert Hub и routing keys, по которым она получает сообщения из exchange."""

    exchange: str
    queue: str
    routing_keys: tuple[str, ...]


PFT_TELEMETRY_EXCHANGE = "pft.telemetry"
TMS_EVENTS_EXCHANGE = "tms.events"

PFT_TELEMETRY_QUEUE = "alerthub.pft.telemetry"
PFT_HEARTBEAT_QUEUE = "alerthub.pft.heartbeat"
TMS_EVENTS_QUEUE = "alerthub.tms.events"

QUEUE_BINDINGS: tuple[QueueBinding, ...] = (
    QueueBinding(PFT_TELEMETRY_EXCHANGE, PFT_TELEMETRY_QUEUE, ("telemetry.#",)),
    QueueBinding(PFT_TELEMETRY_EXCHANGE, PFT_HEARTBEAT_QUEUE, ("pft.heartbeat",)),
    QueueBinding(TMS_EVENTS_EXCHANGE, TMS_EVENTS_QUEUE, ("trip.*", "order.*", "employee.*")),
)
"""Все долговечные очереди — quorum (AGENTS 4, п. 27). Consumers: pft.telemetry — этап 1, tms.events — этап 2."""
