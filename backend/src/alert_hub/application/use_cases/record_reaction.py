"""Принять реакцию получателя и пересчитать статус алерта (FR-31…FR-35; AGENTS 4, пп. 5, 21; AGENTS 9.2).

Общий сценарий для всех источников: REST, одноразовая ссылка, кнопки Telegram/Viber, TruckOffice.
Алерт блокируется (SELECT ... FOR UPDATE): две одновременные реакции применяются по очереди, и политика
all_required видит обе (иначе алерт с тремя обязательными получателями мог бы не закрыться).
"""

from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import NotificationStore
from alert_hub.application.use_cases.escalate_assignment import EscalateAssignment
from alert_hub.application.use_cases.notification_jobs import cancel_pending_sends
from alert_hub.application.use_cases.reaction_escalation import escalate_after_reaction
from alert_hub.application.use_cases.reassign_assignment import check_reassign_target, reassign
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.assignment_lifecycle import apply_reaction
from alert_hub.domain.alerts.errors import AlertAlreadyClosedError, AlertNotFoundError, NotRecipientError
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.reaction_effect import alert_events_after_reaction
from alert_hub.domain.alerts.statuses import (
    CLOSED_ALERT_STATUSES,
    AlertStatus,
    AssignmentStatus,
    Reaction,
    ReactionSource,
)
from alert_hub.domain.journal.timeline import Actor, TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ReactionCommand:
    """Реакция: на какой алерт, кто реагирует (сотрудник), что и откуда; actor — кто прислал (клиент API, бот).

    reassign_to — новый получатель для reassigned (FR-35). comment — короткий комментарий сотрудника.
    """

    alert_id: UUID
    employee_id: UUID
    reaction: Reaction
    source: ReactionSource
    actor: Actor
    comment: str | None = None
    reassign_to: UUID | None = None


@dataclass(frozen=True, slots=True)
class ReactionOutcome:
    """Итог: новый статус получателя и алерта, а при reassigned — id нового назначения."""

    alert_id: UUID
    assignment_id: UUID
    assignment_status: AssignmentStatus
    alert_status: AlertStatus
    new_assignment_id: UUID | None = None


class RecordReaction:
    """Применяет реакцию в переданной транзакции; коммит — за вызывающим сценарием."""

    def __init__(self, journal: RecordAlertEvent, escalate: EscalateAssignment, clock: Clock) -> None:
        self._journal = journal
        self._escalate = escalate
        self._clock = clock

    async def execute(self, store: NotificationStore, command: ReactionCommand) -> ReactionOutcome:
        """Ошибки: AlertNotFoundError, AlertAlreadyClosedError, NotRecipientError,
        InvalidReactionTransitionError, ReassignTargetError — реакция не применяется вовсе.
        """
        alert = await _lock_open_alert(store, command.alert_id)
        assignment = await _recipient_assignment(store, command)
        status = apply_reaction(assignment.status, command.reaction)
        target_id = None
        if command.reaction is Reaction.REASSIGNED:
            target_id = await check_reassign_target(store, assignment, command.reassign_to)
        reacted = await self._save(store, assignment, command, status)
        await self._append_reaction(store, reacted, command)
        new_assignment = None if target_id is None else await reassign(store, reacted, target_id, self._clock.now())
        alert = await self._update_alert(store, alert, status, command.actor)
        await _cancel_needless_sends(store, alert, reacted, command.reaction)
        if alert.status not in CLOSED_ALERT_STATUSES:
            await escalate_after_reaction(store, self._escalate, reacted, command.reaction)
        logger.info("reaction_recorded", alert_id=str(alert.id), reaction=command.reaction.value,
                    source=command.source.value, alert_status=alert.status.value)  # fmt: skip
        new_id = None if new_assignment is None else new_assignment.id
        return ReactionOutcome(alert.id, reacted.id, reacted.status, alert.status, new_id)

    async def _save(
        self, store: NotificationStore, assignment: AlertAssignment, command: ReactionCommand, status: AssignmentStatus
    ) -> AlertAssignment:
        # help_requested статус не меняет (FR-43): следующий уровень подключает escalate_after_reaction.
        if command.reaction is Reaction.HELP_REQUESTED:
            return assignment
        changed = replace(
            assignment,
            status=status,
            reacted_at=self._clock.now(),
            reacted_via=command.source.value,
            comment=command.comment,
        )
        return await store.assignments.save_assignment(changed)

    async def _append_reaction(
        self, store: NotificationStore, assignment: AlertAssignment, command: ReactionCommand
    ) -> None:
        details = (
            ("assignment_id", str(assignment.id)),
            ("reaction", command.reaction.value),
            ("source", command.source.value),
        )
        entry = TimelineEntry(uuid4(), assignment.alert_id, AlertEvent.REACTION.value, self._clock.now(),
                              command.actor.type, command.actor.id, details)  # fmt: skip
        await store.timeline.append(entry)

    async def _update_alert(
        self, store: NotificationStore, alert: Alert, reacted: AssignmentStatus, actor: Actor
    ) -> Alert:
        alert_type = await store.alert_types.get(alert.type_code)
        if alert_type is None:
            raise AlertNotFoundError(f"Тип алерта {alert.type_code} не найден")
        assignments = await store.assignments.list_assignments(alert.id)
        events = alert_events_after_reaction(alert.status, reacted, alert_type.closing_policy, assignments)
        for event in events:
            alert = await self._journal.execute(store, AlertChange(alert, event, self._clock.now(), actor=actor))
        return alert


async def _lock_open_alert(store: NotificationStore, alert_id: UUID) -> Alert:
    alert = await store.alerts.lock(alert_id)
    if alert is None:
        raise AlertNotFoundError(f"Алерт {alert_id} не найден")
    if alert.status in CLOSED_ALERT_STATUSES:
        raise AlertAlreadyClosedError(f"Алерт {alert_id} уже закрыт")
    return alert


async def _recipient_assignment(store: NotificationStore, command: ReactionCommand) -> AlertAssignment:
    # Читаем после блокировки алерта: видим реакции, закоммиченные перед нами (AGENTS 9.2).
    mine = [item for item in await store.assignments.list_assignments(command.alert_id)
            if item.employee_id == command.employee_id]  # fmt: skip
    if not mine:
        raise NotRecipientError("Сотрудник не получатель этого алерта")
    return mine[-1]


async def _cancel_needless_sends(
    store: NotificationStore, alert: Alert, assignment: AlertAssignment, reaction: Reaction
) -> None:
    # Закрытый алерт — уведомлять больше некого; ответивший получатель — повторы ему не нужны.
    if alert.status in CLOSED_ALERT_STATUSES:
        await cancel_pending_sends(store.jobs, await store.assignments.list_assignments(alert.id))
    elif reaction is not Reaction.HELP_REQUESTED:
        await cancel_pending_sends(store.jobs, [assignment])
