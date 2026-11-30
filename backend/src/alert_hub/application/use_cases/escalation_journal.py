"""Записи эскалации в журнал алерта и TECH-DELIVERY, если на следующем уровне никого нет (FR-40; AGENTS 4, п. 11).

Отдельно от сценария эскалации, чтобы он остался коротким: здесь только «что написать и куда».
Журнал не хранит персональных данных — только id назначений, уровни и роли (AGENTS 4, п. 23).
"""

from dataclasses import dataclass

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.escalation_targets import EscalationSource, NextLevel
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.escalation import escalation_event
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.technical_types import TECH_DELIVERY
from alert_hub.domain.models.alert import Alert, AlertAssignment

Details = tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class LevelReport:
    """Что получилось при подключении уровня: источник, план и реально созданные назначения."""

    source: EscalationSource
    next_level: NextLevel
    created: tuple[AlertAssignment, ...]


class EscalationJournal:
    """Пишет события эскалации через RecordAlertEvent: статус алерта по-прежнему выводится из журнала."""

    def __init__(self, journal: RecordAlertEvent, technical_alerts: RaiseTechnicalAlert, clock: Clock) -> None:
        self._journal = journal
        self._technical_alerts = technical_alerts
        self._clock = clock

    async def sla_expired(self, store: AlertsStore, alert: Alert, assignment: AlertAssignment) -> Alert:
        """У получателя истёк SLA: pending → timed_out (диаграмма 4.7)."""
        details = (("assignment_id", str(assignment.id)), ("level", str(assignment.level)))
        return await self._record(store, alert, AlertEvent.SLA_EXPIRED, details)

    async def exhausted(self, store: AlertsStore, source: EscalationSource) -> Alert:
        """Выше уровней нет: алерт остаётся у тех, кто уже назначен (они могут ответить и после SLA)."""
        return await self._record(store, source.alert, AlertEvent.ESCALATION_EXHAUSTED, _source_details(source))

    async def level_added(self, store: AlertsStore, report: LevelReport) -> Alert:
        """Подключён следующий уровень. Никого не нашли — no_recipients и TECH-DELIVERY администратору."""
        source = report.source
        level = str(report.next_level.planned[0].level) if report.next_level.planned else ""
        details = (*_source_details(source), ("level", level), ("added", str(len(report.created))))
        event = escalation_event(source.alert.status, source.assignment)
        alert = await self._record(store, source.alert, event, details)
        if report.next_level.planned:
            return alert
        roles = ",".join(role.value for role in report.next_level.roles)
        alert = await self._record(store, alert, AlertEvent.NO_RECIPIENTS, (("roles", roles),))
        if alert.type_code == TECH_DELIVERY:
            return alert  # TECH-DELIVERY о самом себе не создаём, иначе бесконечная цепочка (как в OpenAlert)
        issue_details = (("alert_id", str(alert.id)), ("reason", "no_recipients_on_escalation"), ("roles", roles))
        values = DedupValues(TECH_DELIVERY, origin_type_code=alert.type_code)
        await self._technical_alerts.execute(store, TechnicalIssue(values, issue_details))
        return alert

    async def _record(self, store: AlertsStore, alert: Alert, event: AlertEvent, details: Details) -> Alert:
        return await self._journal.execute(store, AlertChange(alert, event, self._clock.now(), details))


def _source_details(source: EscalationSource) -> Details:
    return (("assignment_id", str(source.assignment.id)), ("reason", source.reason.value))
