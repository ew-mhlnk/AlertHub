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

QUEUE_BINDINGS: tuple[QueueBinding, ...] = (
    QueueBinding(PFT_TELEMETRY_EXCHANGE, PFT_TELEMETRY_QUEUE, ("telemetry.#",)),
    QueueBinding(PFT_TELEMETRY_EXCHANGE, "alerthub.pft.heartbeat", ("pft.heartbeat",)),
    QueueBinding(TMS_EVENTS_EXCHANGE, "alerthub.tms.events", ("trip.*", "order.*")),
)
"""Все долговечные очереди — quorum (AGENTS 4, п. 27). Consumer pft.telemetry — этап 1, остальные — дальше."""
