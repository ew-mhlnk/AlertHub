"""Что делать с опоздавшим алертом, когда нарушение уже в прошлом (FR-13; AGENTS 4, пп. 6, 7, 14)."""

from enum import StrEnum

from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.statuses import LatePolicy


class Routing(StrEnum):
    """Как алерт доходит до людей (AGENTS 4, п. 7).

    normal — уведомления и пошаговая SLA-эскалация (FR-40); without_escalation — уведомления без таймеров SLA;
    silent — ответственные назначаются, но срочных уведомлений нет: алерт сразу закрыт, им уходит тихое письмо.
    """

    NORMAL = "normal"
    WITHOUT_ESCALATION = "without_escalation"
    SILENT = "silent"


def routing_for(alert_type: AlertType, late: bool) -> Routing:
    """Маршрут алерта по late_policy его типа. Неопоздавший алерт всегда идёт обычным маршрутом."""
    return routing_by_policy(alert_type.late_policy, late)


def routing_by_policy(late_policy: LatePolicy, late: bool) -> Routing:
    """То же по самой политике — для выборок, где справочник целиком не читается."""
    if not late or late_policy is LatePolicy.ESCALATE_NORMALLY:
        return Routing.NORMAL
    if late_policy is LatePolicy.NOTIFY_WITHOUT_ESCALATION:
        return Routing.WITHOUT_ESCALATION
    return Routing.SILENT


def closes_on_creation(alert_type: AlertType, late: bool) -> bool:
    """True — опоздавший алерт сразу закрывается как auto_resolved с записью в журнал.

    Это только политика auto_resolve_with_report. При escalate_normally и notify_without_escalation
    алерт остаётся открытым: нарушение в прошлом, но груз нужно проверить людям. Различие этих двух
    политик — маршрут уведомлений и эскалации (routing_for), на создание алерта оно не влияет.
    """
    return routing_for(alert_type, late) is Routing.SILENT


def auto_closes_by_readings(alert_type: AlertType, late: bool) -> bool:
    """True — алерт закрывается сам, когда показатель вернулся в норму на окно M (FR-1, FR-2, FR-44).

    Опоздавший алерт показаниями не закрывается: возврат в норму уже был известен при его создании,
    и закрыть его так значило бы молча спрятать нарушение. Его закрывает политика или человек.
    """
    return alert_type.auto_resolvable and not late
