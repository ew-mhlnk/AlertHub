"""События журнала алерта (AlertTimeline, ТЗ 6.2). Часть из них меняет статус, часть только записывается."""

from enum import StrEnum


class AlertEvent(StrEnum):
    """Имя события в AlertTimeline.event."""

    CREATED = "created"
    NOTIFIED = "notified"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED_BY_POLICY = "resolved_by_policy"
    AUTO_RESOLVED = "auto_resolved"
    CLOSED_MANUALLY = "closed_manually"
    VIOLATION_REPEATED = "violation_repeated"
    ORDER_CANCELLED = "order_cancelled"
    REACTION = "reaction"
    NO_RECIPIENTS = "no_recipients"
    DELIVERY_FAILED = "delivery_failed"


INFORMATIONAL_EVENTS: frozenset[AlertEvent] = frozenset(
    {
        AlertEvent.VIOLATION_REPEATED,
        AlertEvent.ORDER_CANCELLED,
        AlertEvent.REACTION,
        AlertEvent.NO_RECIPIENTS,
        AlertEvent.DELIVERY_FAILED,
    }
)
"""События, которые только пишутся в журнал и статус не меняют.

Повторное срабатывание (FR-14), реакция получателя (FR-31: статус алерта меняют отдельные события
acknowledged / resolved_by_policy), «некому сообщить» (AGENTS 4, п. 11), «все каналы исчерпаны» (п. 26).
"""
