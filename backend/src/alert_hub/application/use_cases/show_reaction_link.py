"""Карточка алерта по одноразовой ссылке: GET /api/v1/reaction-links/{token} (FR-33, FR-34; AGENTS 4, п. 17).

Открытие ссылки ничего не меняет и токен не тратит: почтовые сканеры открывают ссылки сами.
На карточке минимум данных (без ФИО и телефонов): страницу может открыть посторонний, получивший письмо.
"""

from dataclasses import dataclass
from datetime import datetime

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import (
    NotificationStore,
    NotificationUnitOfWorkFactory,
    StoredReactionLink,
)
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.domain.alerts.assignment_lifecycle import allowed_reactions
from alert_hub.domain.alerts.errors import AlertNotFoundError, ReactionLinkGoneError
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, Reaction
from alert_hub.domain.models.enums import Severity

LINK_REACTIONS_EXCLUDED = frozenset({Reaction.REASSIGNED})
"""По ссылке нельзя переназначить: на странице нет выбора нового получателя (FR-35 — через TruckOffice и API)."""


@dataclass(frozen=True, slots=True)
class ReactionLinkCard:
    """Что показывает страница /r/{token}. allowed_reactions пуст — алерт закрыт или получатель уже ответил."""

    alert_type_code: str
    alert_title: str
    severity: Severity
    tms_trip_id: str | None
    triggered_at: datetime
    allowed_reactions: tuple[Reaction, ...]
    expires_at: datetime


def usable_link(link: StoredReactionLink | None, now: datetime) -> StoredReactionLink:
    """Ссылка, по которой ещё можно ответить. Нет такой — AlertNotFoundError (404), использована или истекла — 410."""
    if link is None:
        raise AlertNotFoundError("Ссылка не найдена")
    if link.used_at is not None or link.expires_at <= now:
        raise ReactionLinkGoneError("Ссылка уже использована или истекла")
    return link


class ShowReactionLink:
    """Читает карточку без изменений в БД."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, tokens: TokenHasher, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens
        self._clock = clock

    async def execute(self, token: str) -> ReactionLinkCard:
        """Ошибки: AlertNotFoundError (404), ReactionLinkGoneError (410)."""
        async with self._unit_of_work() as store:
            link = usable_link(await store.reaction_links.find(self._tokens.hash(token)), self._clock.now())
            return await _card(store, link)


async def _card(store: NotificationStore, link: StoredReactionLink) -> ReactionLinkCard:
    assignment = await store.assignments.get_assignment(link.assignment_id)
    alert = None if assignment is None else await store.alerts.get(assignment.alert_id)
    if assignment is None or alert is None:
        raise AlertNotFoundError("Алерт по ссылке не найден")
    alert_type = await store.alert_types.get(alert.type_code)
    reactions: tuple[Reaction, ...] = ()
    if alert.status not in CLOSED_ALERT_STATUSES:
        reactions = tuple(item for item in allowed_reactions(assignment.status) if item not in LINK_REACTIONS_EXCLUDED)
    return ReactionLinkCard(
        alert_type_code=alert.type_code,
        alert_title=alert_type.title if alert_type is not None and alert_type.title else alert.type_code,
        severity=alert.severity,
        tms_trip_id=alert.criteria_snapshot.tms_trip_id,
        triggered_at=alert.triggered_at,
        allowed_reactions=reactions,
        expires_at=link.expires_at,
    )
