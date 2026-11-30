"""Сборка сценария эскалации из общих частей: им пользуются и API (реакции), и воркер (таймеры SLA)."""

from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.escalate_assignment import EscalateAssignment
from alert_hub.application.use_cases.escalation_journal import EscalationJournal
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent


def build_escalate_assignment(journal: RecordAlertEvent, clock: Clock) -> EscalateAssignment:
    """EscalateAssignment с журналом и TECH-DELIVERY (если на следующем уровне никого не нашли)."""
    technical_alerts = RaiseTechnicalAlert(OpenAlert(clock, AssignRecipients(clock), journal), journal, clock)
    return EscalateAssignment(EscalationJournal(journal, technical_alerts, clock), clock)
