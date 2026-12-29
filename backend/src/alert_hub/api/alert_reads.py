"""Сценарии чтения алертов для роутеров и их сборка (ТЗ 7.1; AGENTS 4, п. 21)."""

from dataclasses import dataclass

from alert_hub.application.ports.alert_queries import AlertQueries
from alert_hub.application.use_cases.list_alerts import ListAlerts
from alert_hub.application.use_cases.list_employee_alerts import ListEmployeeAlerts
from alert_hub.application.use_cases.show_alert import ShowAlert
from alert_hub.application.use_cases.show_alert_timeline import ShowAlertTimeline


@dataclass(frozen=True, slots=True)
class AlertReads:
    """Сценарии чтения алертов: список, карточка, журнал, «мои алерты»."""

    list_alerts: ListAlerts
    show_alert: ShowAlert
    show_timeline: ShowAlertTimeline
    list_employee_alerts: ListEmployeeAlerts


def build_alert_reads(queries: AlertQueries) -> AlertReads:
    """Все сценарии чтения работают поверх одного порта запросов."""
    return AlertReads(ListAlerts(queries), ShowAlert(queries), ShowAlertTimeline(queries), ListEmployeeAlerts(queries))
