"""Машина состояний получателя (диаграмма 4.7 + переходы AGENTS 4, п. 5; FR-31, FR-35, FR-43).

Реакции приходят из TruckOffice, Telegram, по ссылке и через REST (FR-33, этап 3); переходы — только здесь.
"""

from alert_hub.domain.alerts.errors import InvalidReactionTransitionError
from alert_hub.domain.alerts.statuses import AssignmentStatus, Reaction

_TRANSITIONS: dict[AssignmentStatus, dict[Reaction, AssignmentStatus]] = {
    AssignmentStatus.PENDING: {
        Reaction.ACKNOWLEDGED: AssignmentStatus.ACKNOWLEDGED,
        Reaction.REASSIGNED: AssignmentStatus.REASSIGNED,
        Reaction.REJECTED: AssignmentStatus.REJECTED,
    },
    AssignmentStatus.TIMED_OUT: {
        # Сотрудник ответил после эскалации (AGENTS 4, п. 5, D-7).
        Reaction.ACKNOWLEDGED: AssignmentStatus.ACKNOWLEDGED,
        Reaction.IN_PROGRESS: AssignmentStatus.IN_PROGRESS,
        Reaction.RESOLVED: AssignmentStatus.RESOLVED,
        Reaction.REASSIGNED: AssignmentStatus.REASSIGNED,
        Reaction.REJECTED: AssignmentStatus.REJECTED,
    },
    AssignmentStatus.ACKNOWLEDGED: {
        Reaction.IN_PROGRESS: AssignmentStatus.IN_PROGRESS,
        Reaction.RESOLVED: AssignmentStatus.RESOLVED,
        Reaction.REASSIGNED: AssignmentStatus.REASSIGNED,
    },
    AssignmentStatus.IN_PROGRESS: {
        Reaction.RESOLVED: AssignmentStatus.RESOLVED,
        Reaction.REASSIGNED: AssignmentStatus.REASSIGNED,
    },
}
"""Терминальные статусы (resolved, reassigned, rejected) реакций не принимают."""

_HELP_ALLOWED = frozenset(
    {AssignmentStatus.PENDING, AssignmentStatus.TIMED_OUT, AssignmentStatus.ACKNOWLEDGED, AssignmentStatus.IN_PROGRESS}
)


TERMINAL_STATUSES: frozenset[AssignmentStatus] = frozenset(
    {AssignmentStatus.RESOLVED, AssignmentStatus.REASSIGNED, AssignmentStatus.REJECTED}
)
"""Получатель в этих статусах больше не реагирует и не ждёт уведомлений."""


def allowed_reactions(status: AssignmentStatus) -> tuple[Reaction, ...]:
    """Какие реакции получатель может отправить сейчас — для кнопок в Telegram и на странице ссылки."""
    reactions = list(_TRANSITIONS.get(status, {}))
    if status in _HELP_ALLOWED:
        reactions.append(Reaction.HELP_REQUESTED)
    return tuple(reactions)


def apply_reaction(status: AssignmentStatus, reaction: Reaction) -> AssignmentStatus:
    """Статус получателя после реакции. Недопустимая реакция — InvalidReactionTransitionError.

    help_requested не закрывает назначение и статус не меняет: эскалацию на следующий уровень
    сразу запускает сценарий эскалации (FR-43, этап 4).
    """
    if reaction is Reaction.HELP_REQUESTED:
        if status not in _HELP_ALLOWED:
            raise InvalidReactionTransitionError(f"Реакция {reaction} недопустима в статусе {status}")
        return status
    target = _TRANSITIONS.get(status, {}).get(reaction)
    if target is None:
        raise InvalidReactionTransitionError(f"Реакция {reaction} недопустима в статусе {status}")
    return target


def time_out(status: AssignmentStatus) -> AssignmentStatus:
    """Истёк SLA получателя: pending → timed_out (4.7). Ответившего получателя SLA не касается."""
    if status is not AssignmentStatus.PENDING:
        raise InvalidReactionTransitionError(f"SLA не может истечь в статусе {status}")
    return AssignmentStatus.TIMED_OUT
