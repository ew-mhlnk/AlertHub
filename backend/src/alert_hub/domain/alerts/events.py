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


INFORMATIONAL_EVENTS: frozenset[AlertEvent] = frozenset(
    {
        AlertEvent.VIOLATION_REPEATED,
        AlertEvent.ORDER_CANCELLED,
    }
)
"""События, которые только пишутся в журнал и статус не меняют (например, повторное срабатывание, FR-14)."""
