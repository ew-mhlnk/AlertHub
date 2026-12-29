"""Эскалация по одному получателю: SLA истёк, попросили помощи или все обязательные отказались (FR-40…FR-43).

Сценарий работает в переданной транзакции и блокирует алерт (SELECT ... FOR UPDATE), поэтому реакция
получателя и срабатывание таймера одного алерта идут строго по очереди (AGENTS 9.2). Повторный запуск
(вторая реплика после истечения аренды, дубль таймера) ничего не дублирует: истёкший SLA уже отмечен,
а у назначения стоит escalated_at (NFR-4).
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import UUID

import structlog

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.clock import Clock
from alert_hub.application.use_cases.escalation_jobs import EscalationRequest
from alert_hub.application.use_cases.escalation_journal import EscalationJournal, LevelReport
from alert_hub.application.use_cases.escalation_targets import EscalationSource, plan_next_level
from alert_hub.application.use_cases.role_resolver import RoleResolver
from alert_hub.application.use_cases.start_assignments import AssignmentStart, start_assignments
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.assignment_lifecycle import time_out
from alert_hub.domain.alerts.errors import AlertNotFoundError
from alert_hub.domain.alerts.escalation import EscalationReason
from alert_hub.domain.alerts.late_policy import routing_for
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, AssignmentStatus
from alert_hub.domain.models.alert import Alert, AlertAssignment

logger = structlog.get_logger(__name__)


class EscalationResult(StrEnum):
    """Чем закончилась попытка эскалации."""

    ESCALATED = "escalated"
    EXHAUSTED = "exhausted"
    NO_RECIPIENTS = "no_recipients"
    ALREADY_ANSWERED = "already_answered"
    ALREADY_ESCALATED = "already_escalated"
    ALERT_CLOSED = "alert_closed"


@dataclass(frozen=True, slots=True)
class EscalationOutcome:
    """Итог: что произошло и какие назначения добавлены на следующем уровне."""

    result: EscalationResult
    added: tuple[UUID, ...] = ()


class EscalateAssignment:
    """Подключает следующий уровень для одного получателя. Коммит — за вызывающим сценарием."""

    def __init__(self, journal: EscalationJournal, clock: Clock) -> None:
        self._journal = journal
        self._clock = clock
        self._roles = RoleResolver()

    async def execute(self, store: AlertsStore, request: EscalationRequest) -> EscalationOutcome:
        """Назначение или алерт не найдены — AlertNotFoundError (данные удалены: задачу повторять незачем)."""
        alert = await _lock_alert_of(store, request.assignment_id)
        if alert.status in CLOSED_ALERT_STATUSES:
            return EscalationOutcome(EscalationResult.ALERT_CLOSED)
        # Читаем назначение после блокировки алерта: видим реакцию, закоммиченную перед нами.
        assignment = await _assignment(store, request.assignment_id)
        if request.reason is EscalationReason.SLA_EXPIRED:
            if assignment.status is not AssignmentStatus.PENDING:
                return EscalationOutcome(EscalationResult.ALREADY_ANSWERED)
            assignment = await self._time_out(store, alert, assignment)
        if assignment.escalated_at is not None:
            return EscalationOutcome(EscalationResult.ALREADY_ESCALATED)
        outcome = await self._escalate(store, alert, assignment, request.reason)
        logger.warning("assignment_escalated", alert_id=str(alert.id), assignment_id=str(assignment.id),
                       reason=request.reason.value, result=outcome.result.value, added=len(outcome.added))  # fmt: skip
        return outcome

    async def _time_out(self, store: AlertsStore, alert: Alert, assignment: AlertAssignment) -> AlertAssignment:
        expired = await store.assignments.save_assignment(replace(assignment, status=time_out(assignment.status)))
        await self._journal.sla_expired(store, alert, expired)
        return expired

    async def _escalate(
        self, store: AlertsStore, alert: Alert, assignment: AlertAssignment, reason: EscalationReason
    ) -> EscalationOutcome:
        now = self._clock.now()
        source = EscalationSource(alert, assignment, reason, now)
        next_level = await plan_next_level(store, self._roles, source)
        # Отмечаем назначение до добавления уровня: второй запуск увидит отметку и остановится.
        await store.assignments.save_assignment(replace(assignment, escalated_at=now))
        if next_level.exhausted:
            await self._journal.exhausted(store, source)
            return EscalationOutcome(EscalationResult.EXHAUSTED)
        alert_type = await _alert_type(store, alert)
        start = AssignmentStart(alert.id, now, routing_for(alert_type, alert.late), alert_type.working_hours)
        created = await start_assignments(store, start, next_level.planned)
        report = LevelReport(source, next_level, tuple(created))
        await self._journal.level_added(store, report)
        if not next_level.planned:
            return EscalationOutcome(EscalationResult.NO_RECIPIENTS)
        return EscalationOutcome(EscalationResult.ESCALATED, tuple(item.id for item in created))


async def _lock_alert_of(store: AlertsStore, assignment_id: UUID) -> Alert:
    assignment = await _assignment(store, assignment_id)
    alert = await store.alerts.lock(assignment.alert_id)
    if alert is None:
        raise AlertNotFoundError(f"Алерт назначения {assignment_id} не найден")
    return alert


async def _assignment(store: AlertsStore, assignment_id: UUID) -> AlertAssignment:
    assignment = await store.assignments.get_assignment(assignment_id)
    if assignment is None:
        raise AlertNotFoundError(f"Назначение {assignment_id} не найдено")
    return assignment


async def _alert_type(store: AlertsStore, alert: Alert) -> AlertType:
    alert_type = await store.alert_types.get(alert.type_code)
    if alert_type is None:
        raise AlertNotFoundError(f"Тип алерта {alert.type_code} не найден")
    return alert_type
