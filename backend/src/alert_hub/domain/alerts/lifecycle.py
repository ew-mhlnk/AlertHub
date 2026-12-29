"""Машина состояний алерта (диаграмма 4.6 + ручное закрытие AGENTS 4, п. 10).

Статус не присваивается напрямую (AGENTS 3, п. 7): он выводится из событий журнала. Поле Alert.status —
кэш этого вывода для быстрых запросов, и меняет его только apply_event.
"""

from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime

from alert_hub.domain.alerts.errors import InvalidAlertTransitionError
from alert_hub.domain.alerts.events import INFORMATIONAL_EVENTS, AlertEvent
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, AlertStatus, Resolution
from alert_hub.domain.models.alert import Alert

_OPEN_TO_MANUAL_CLOSE = frozenset({AlertEvent.CLOSED_MANUALLY})

_ALLOWED: dict[AlertStatus, frozenset[AlertEvent]] = {
    AlertStatus.CREATED: frozenset({AlertEvent.NOTIFIED, AlertEvent.AUTO_RESOLVED}) | _OPEN_TO_MANUAL_CLOSE,
    AlertStatus.NOTIFIED: frozenset({AlertEvent.ACKNOWLEDGED, AlertEvent.ESCALATED, AlertEvent.AUTO_RESOLVED})
    | _OPEN_TO_MANUAL_CLOSE,
    AlertStatus.ESCALATED: frozenset({AlertEvent.ESCALATED, AlertEvent.ACKNOWLEDGED, AlertEvent.AUTO_RESOLVED})
    | _OPEN_TO_MANUAL_CLOSE,
    AlertStatus.ACKNOWLEDGED: frozenset(
        {AlertEvent.ACKNOWLEDGED, AlertEvent.RESOLVED_BY_POLICY, AlertEvent.ESCALATED, AlertEvent.CAUSE_FIXED}
    )
    | _OPEN_TO_MANUAL_CLOSE,
    AlertStatus.RESOLVED: frozenset(),
    AlertStatus.AUTO_RESOLVED: frozenset(),
}
"""Разрешённые переходы. Из acknowledged авто-закрытия нет: по диаграмме 4.6 его закрывает политика закрытия.

Исключение — cause_fixed: просьба заполнить заказ закрывается, когда поле заполнили, даже если менеджер уже
нажал «Принял» (D-14). На алерты по грузу это не распространяется.
"""

_TARGET: dict[AlertEvent, AlertStatus] = {
    AlertEvent.NOTIFIED: AlertStatus.NOTIFIED,
    AlertEvent.ACKNOWLEDGED: AlertStatus.ACKNOWLEDGED,
    AlertEvent.ESCALATED: AlertStatus.ESCALATED,
    AlertEvent.RESOLVED_BY_POLICY: AlertStatus.RESOLVED,
    AlertEvent.AUTO_RESOLVED: AlertStatus.AUTO_RESOLVED,
    AlertEvent.CAUSE_FIXED: AlertStatus.AUTO_RESOLVED,
    AlertEvent.CLOSED_MANUALLY: AlertStatus.RESOLVED,
}

_RESOLUTION: dict[AlertEvent, Resolution] = {
    AlertEvent.RESOLVED_BY_POLICY: Resolution.POLICY,
    AlertEvent.AUTO_RESOLVED: Resolution.AUTO,
    AlertEvent.CAUSE_FIXED: Resolution.AUTO,
    AlertEvent.CLOSED_MANUALLY: Resolution.MANUAL,
}


def can_apply(status: AlertStatus, event: AlertEvent) -> bool:
    """Можно ли записать событие при этом статусе (информационные события — только в открытый алерт)."""
    if event in INFORMATIONAL_EVENTS:
        return status not in CLOSED_ALERT_STATUSES
    return event in _ALLOWED[status]


def status_after(status: AlertStatus, event: AlertEvent) -> AlertStatus:
    """Статус после события. Недопустимый переход — InvalidAlertTransitionError."""
    if not can_apply(status, event):
        raise InvalidAlertTransitionError(f"Событие {event} недопустимо в статусе {status}")
    return _TARGET.get(event, status)


def status_from_journal(events: Iterable[AlertEvent]) -> AlertStatus:
    """Вычисляет статус по журналу. Первым событием всегда идёт created."""
    iterator = iter(events)
    if next(iterator, None) is not AlertEvent.CREATED:
        raise InvalidAlertTransitionError("Журнал алерта должен начинаться с события created")
    status = AlertStatus.CREATED
    for event in iterator:
        status = status_after(status, event)
    return status


def apply_event(alert: Alert, event: AlertEvent, occurred_at: datetime) -> Alert:
    """Новый снимок алерта после события журнала: статус, способ и время закрытия.

    occurred_at для закрывающих событий становится resolved_at (для авто-закрытия — время
    на устройстве, когда показатель продержался в норме окно M).
    """
    status = status_after(alert.status, event)
    resolution = _RESOLUTION.get(event)
    if resolution is None:
        return replace(alert, status=status)
    # version не трогаем: её проверяет и увеличивает репозиторий при сохранении (AGENTS 9.2).
    return replace(alert, status=status, resolution=resolution, resolved_at=occurred_at)
