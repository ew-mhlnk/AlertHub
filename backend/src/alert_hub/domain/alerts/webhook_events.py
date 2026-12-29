"""Какие события журнала алерта уходят подписчикам webhooks и под каким типом (ТЗ 7.2; contracts/webhook-events)."""

from collections.abc import Mapping

from alert_hub.domain.alerts.events import AlertEvent

WEBHOOK_EVENT_TYPES: Mapping[str, str] = {
    AlertEvent.CREATED.value: "alert.created",
    AlertEvent.REACTION.value: "alert.reacted",
    AlertEvent.ESCALATED.value: "alert.escalated",
    AlertEvent.RESOLVED_BY_POLICY.value: "alert.resolved",
    AlertEvent.CLOSED_MANUALLY.value: "alert.resolved",
    AlertEvent.AUTO_RESOLVED.value: "alert.auto_resolved",
    AlertEvent.CAUSE_FIXED.value: "alert.auto_resolved",
}
"""Событие журнала → event_type webhook. Остальные события (повтор нарушения, SLA и т. п.) наружу не уходят."""


def webhook_event_type(timeline_event: str) -> str | None:
    """Тип события webhook или None, если событие подписчикам не отправляется."""
    return WEBHOOK_EVENT_TYPES.get(timeline_event)
