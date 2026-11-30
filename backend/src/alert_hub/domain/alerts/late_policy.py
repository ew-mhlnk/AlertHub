"""Что делать с опоздавшим алертом, когда нарушение уже в прошлом (FR-13; AGENTS 4, пп. 6, 7, 14)."""

from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.statuses import LatePolicy


def closes_on_creation(alert_type: AlertType, late: bool) -> bool:
    """True — опоздавший алерт сразу закрывается как auto_resolved с записью в журнал.

    Это только политика auto_resolve_with_report. При escalate_normally и notify_without_escalation
    алерт остаётся открытым: нарушение в прошлом, но груз нужно проверить людям. Различие этих двух
    политик — маршрут уведомлений и эскалации (этапы 3 и 4), на создание алерта оно не влияет.
    """
    return late and alert_type.late_policy is LatePolicy.AUTO_RESOLVE_WITH_REPORT


def auto_closes_by_readings(alert_type: AlertType, late: bool) -> bool:
    """True — алерт закрывается сам, когда показатель вернулся в норму на окно M (FR-1, FR-2, FR-44).

    Опоздавший алерт показаниями не закрывается: возврат в норму уже был известен при его создании,
    и закрыть его так значило бы молча спрятать нарушение. Его закрывает политика или человек.
    """
    return alert_type.auto_resolvable and not late
