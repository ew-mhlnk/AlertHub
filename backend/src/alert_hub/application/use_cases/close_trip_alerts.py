"""Авто-закрытие алертов рейса, когда груза больше нет: заказ отменён, убран из рейса или рейс удалён (D-11)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.models.alert import Alert


@dataclass(frozen=True, slots=True)
class AlertClosing:
    """Почему закрываем. fallback — что записать в журнал алерта, на который уже отреагировали:

    по диаграмме 4.6 авто-закрытием он не закрывается, его закроют люди.
    """

    fallback: AlertEvent
    occurred_at: datetime
    details: tuple[tuple[str, str], ...]


async def close_trip_alerts(
    journal: RecordAlertEvent, store: AlertsStore, alerts: Iterable[Alert], closing: AlertClosing
) -> None:
    """Закрывает алерты или пишет причину в журнал, если авто-закрытие уже недопустимо."""
    for alert in alerts:
        can_close = can_apply(alert.status, AlertEvent.AUTO_RESOLVED)
        event = AlertEvent.AUTO_RESOLVED if can_close else closing.fallback
        await journal.execute(store, AlertChange(alert, event, closing.occurred_at, closing.details))
