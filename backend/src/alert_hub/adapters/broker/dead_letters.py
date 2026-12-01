"""Consumer alerthub.dlq: всё, что брокер переложил в DLQ, — в dlq_messages и TECH-DLQ (AGENTS 11.3; 4, пп. 14, 29).

Сообщения, которые отбраковал сам Alert Hub (битая схема, reject), уже записаны RejectMessage: у них
в x-death причина rejected, повторно они не пишутся. Остальное — исчерпан x-delivery-limit (delivery_limit),
истёк TTL, переполнение — записывается здесь, чтобы /api/v1/dlq/messages видел всё, что застряло.
"""

from collections.abc import Awaitable, Callable, Mapping, Sequence

from aio_pika.abc import AbstractIncomingMessage

from alert_hub.adapters.broker.queue_consumer import QueueTarget
from alert_hub.adapters.broker.topology import DEAD_LETTER_QUEUE
from alert_hub.application.ports.telemetry import DeadLetter
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome

ALREADY_RECORDED_REASON = "rejected"
DeadLetterRecord = Callable[[DeadLetter], Awaitable[None]]


def dead_letter_target(record: DeadLetterRecord) -> QueueTarget:
    """Очередь DLQ; record — запись в dlq_messages с техническим алертом (RejectMessage)."""

    async def handle(message: AbstractIncomingMessage) -> IngestionOutcome:
        death = _first_death(message.headers.get("x-death"))
        if death.get("reason") == ALREADY_RECORDED_REASON:
            return IngestionOutcome.DUPLICATE
        await record(_dead_letter(message, death))
        return IngestionOutcome.ACCEPTED

    return QueueTarget(DEAD_LETTER_QUEUE, handle)


def _first_death(raw: object) -> Mapping[str, object]:
    # x-death — список от последнего перекладывания к первому; первый элемент — откуда сообщение пришло в DLQ.
    if isinstance(raw, Sequence) and raw and isinstance(raw[0], Mapping):
        return raw[0]
    return {}


def _dead_letter(message: AbstractIncomingMessage, death: Mapping[str, object]) -> DeadLetter:
    queue, reason = str(death.get("queue", "unknown")), str(death.get("reason", "unknown"))
    routing_keys = death.get("routing-keys")
    routing_key = str(routing_keys[0]) if isinstance(routing_keys, Sequence) and routing_keys else ""
    return DeadLetter(
        source=f"rabbitmq:{queue}",
        routing_key=routing_key or message.routing_key or "",
        message_id=message.message_id,
        error=f"Брокер переложил сообщение в DLQ: причина {reason}, очередь {queue}, раз {death.get('count', 1)}",
        body=message.body,
    )
