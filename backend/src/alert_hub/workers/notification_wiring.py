"""Сборка обработчиков отправки уведомлений и таймеров эскалации из портов (FR-40, FR-50…FR-53; AGENTS 4, п. 26).

Тот же сборщик используют воркер и интеграционные тесты.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notification_channel import NotificationChannel
from alert_hub.application.ports.notifications import NotificationParametersSource, NotificationUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.escalation_assembly import build_escalate_assignment
from alert_hub.application.use_cases.notification_jobs import DIGEST_SCOPE
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.prepare_digest import PrepareDigest
from alert_hub.application.use_cases.prepare_notification import PreparationDependencies, PrepareNotification
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.reaction_link_issuer import ReactionLinkIssuer
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.record_delivery import DeliveryRecorders, RecordDelivery
from alert_hub.application.use_cases.run_due_jobs import JobHandler, handler_key
from alert_hub.application.use_cases.run_escalation_job import RunEscalationJob
from alert_hub.application.use_cases.send_digest import FinishDigest, RetryDigest, SendDigest
from alert_hub.application.use_cases.send_notification import SendNotification
from alert_hub.domain.models.enums import Channel


@dataclass(frozen=True, slots=True)
class NotificationParts:
    """Порты уведомлений: транзакции, каналы, параметры, хэши токенов, часы и адрес страницы реакции."""

    unit_of_work: NotificationUnitOfWorkFactory
    channels: Mapping[Channel, NotificationChannel]
    parameters: NotificationParametersSource
    tokens: TokenHasher
    clock: Clock
    reaction_url_base: str


def build_notification_handlers(parts: NotificationParts) -> Mapping[str, JobHandler]:
    """Обработчики задач send_notification: одно уведомление и сводка (AGENTS 4, п. 26)."""
    journal = RecordAlertEvent(parts.clock)
    technical_alerts = RaiseTechnicalAlert(
        OpenAlert(parts.clock, AssignRecipients(parts.clock), journal), journal, parts.clock
    )
    record = RecordDelivery(
        parts.unit_of_work, parts.parameters, DeliveryRecorders(journal, technical_alerts), parts.clock
    )
    links = ReactionLinkIssuer(parts.tokens, parts.clock, parts.reaction_url_base)
    dependencies = PreparationDependencies(parts.unit_of_work, parts.channels, parts.parameters, links, parts.clock)
    retry_digest = RetryDigest(parts.unit_of_work, parts.parameters, parts.clock)
    finish_digest = FinishDigest(parts.unit_of_work, parts.parameters, record, parts.clock)
    return {
        handler_key(JobKind.SEND_NOTIFICATION): SendNotification(PrepareNotification(dependencies), record),
        handler_key(JobKind.SEND_NOTIFICATION, DIGEST_SCOPE): SendDigest(
            PrepareDigest(dependencies), retry_digest, finish_digest
        ),
    }


def build_escalation_handlers(unit_of_work: NotificationUnitOfWorkFactory, clock: Clock) -> Mapping[str, JobHandler]:
    """Обработчик таймеров SLA (EscalationScheduler, FR-40; NFR-4, NFR-5)."""
    escalate = build_escalate_assignment(RecordAlertEvent(clock), clock)
    return {handler_key(JobKind.ESCALATION): RunEscalationJob(unit_of_work, escalate)}
