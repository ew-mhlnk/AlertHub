"""Сценарии чтения алертов для роутеров и их сборка (ТЗ 7.1; AGENTS 4, п. 21)."""

from dataclasses import dataclass
from typing import Protocol

from alert_hub.application.ports.alert_queries import AlertQueries
from alert_hub.application.ports.employee_alerts import EmployeeAlertQueries
from alert_hub.application.use_cases.employee_alerts import EmployeeAlerts
from alert_hub.application.use_cases.list_alerts import ListAlerts
from alert_hub.application.use_cases.show_alert import ShowAlert
from alert_hub.application.use_cases.show_alert_evidence import ShowAlertEvidence
from alert_hub.application.use_cases.show_alert_timeline import ShowAlertTimeline
from alert_hub.domain.rules.catalog import default_rules


@dataclass(frozen=True, slots=True)
class AlertReads:
    """Сценарии чтения алертов: список, карточка, доказательства, журнал, «мои алерты»."""

    list_alerts: ListAlerts
    show_alert: ShowAlert
    show_evidence: ShowAlertEvidence
    show_timeline: ShowAlertTimeline
    employee_alerts: EmployeeAlerts


class AllAlertQueries(AlertQueries, EmployeeAlertQueries, Protocol):
    """Оба порта чтения: их реализует один адаптер."""


def build_alert_reads(queries: AllAlertQueries) -> AlertReads:
    """Все сценарии чтения работают поверх одного порта запросов."""
    return AlertReads(
        list_alerts=ListAlerts(queries),
        show_alert=ShowAlert(queries),
        show_evidence=ShowAlertEvidence(queries, default_rules()),
        show_timeline=ShowAlertTimeline(queries),
        employee_alerts=EmployeeAlerts(queries),
    )
