"""Реакция по одноразовой ссылке: POST /api/v1/reaction-links/{token}/reactions (FR-34; AGENTS 4, п. 17).

Токен тратится атомарно (UPDATE ... WHERE used_at IS NULL) в той же транзакции, что и реакция:
две одновременные отправки не пройдут обе, а неудачная реакция (недопустимый переход) токен не сжигает.

Каждый токен — ровно одна реакция. Но по диаграмме 4.7 «решено» возможно только после «принял», поэтому,
если получатель ещё не в конечном статусе, в той же транзакции выдаётся новый одноразовый токен на следующий
шаг с тем же сроком жизни. Его видит только тот, кто успешно потратил предыдущий.
"""

from dataclasses import dataclass

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import NewReactionLink, NotificationStore, NotificationUnitOfWorkFactory
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.record_reaction import ReactionCommand, ReactionOutcome, RecordReaction
from alert_hub.application.use_cases.show_reaction_link import LINK_REACTIONS_EXCLUDED, usable_link
from alert_hub.domain.alerts.assignment_lifecycle import TERMINAL_STATUSES
from alert_hub.domain.alerts.errors import AlertNotFoundError, InvalidReactionTransitionError, ReactionLinkGoneError
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES, Reaction, ReactionSource
from alert_hub.domain.journal.timeline import Actor, ActorType

LINK_ACTOR = Actor(ActorType.SYSTEM, "reaction_link")
"""Автор в журнале: сам сотрудник по ссылке; кто именно — видно по assignment_id в записи."""


@dataclass(frozen=True, slots=True)
class LinkReaction:
    """Токен из ссылки и выбранная реакция."""

    token: str
    reaction: Reaction
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class LinkOutcome:
    """Итог реакции и токен следующего шага (None — получатель или алерт уже в конечном статусе)."""

    outcome: ReactionOutcome
    next_token: str | None


class ReactViaLink:
    """Тратит токен и применяет реакцию от имени сотрудника, которому выдана ссылка."""

    def __init__(
        self, unit_of_work: NotificationUnitOfWorkFactory, tokens: TokenHasher, record: RecordReaction, clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens
        self._record = record
        self._clock = clock

    async def execute(self, request: LinkReaction) -> LinkOutcome:
        """Ошибки: 404 (нет ссылки), 410 (использована, истекла), 409 (недопустимый переход)."""
        if request.reaction in LINK_REACTIONS_EXCLUDED:
            raise InvalidReactionTransitionError("Переназначение по ссылке недоступно")
        token_hash = self._tokens.hash(request.token)
        async with self._unit_of_work() as store:
            now = self._clock.now()
            assignment_id = await store.reaction_links.consume(token_hash, now)
            if assignment_id is None:
                usable_link(await store.reaction_links.find(token_hash), now)
                raise ReactionLinkGoneError("Ссылка уже использована")
            assignment = await store.assignments.get_assignment(assignment_id)
            if assignment is None:
                raise AlertNotFoundError("Назначение по ссылке не найдено")
            command = ReactionCommand(assignment.alert_id, assignment.employee_id, request.reaction,
                                      ReactionSource.LINK, LINK_ACTOR, request.comment)  # fmt: skip
            outcome = await self._record.execute(store, command)
            next_token = await self._next_link(store, token_hash, outcome)
            await store.commit()
        return LinkOutcome(outcome, next_token)

    async def _next_link(self, store: NotificationStore, used_hash: str, outcome: ReactionOutcome) -> str | None:
        if outcome.assignment_status in TERMINAL_STATUSES or outcome.alert_status in CLOSED_ALERT_STATUSES:
            return None
        used = await store.reaction_links.find(used_hash)
        if used is None:
            return None
        issued = self._tokens.issue()
        await store.reaction_links.add(NewReactionLink(issued.token_hash, outcome.assignment_id, used.expires_at))
        return issued.token
