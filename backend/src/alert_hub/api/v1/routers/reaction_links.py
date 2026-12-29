"""Страница реакции по одноразовой ссылке: GET карточки и POST реакции (FR-33, FR-34; AGENTS 4, п. 17; D-2).

Без ключа API: ссылку открывает сам сотрудник из письма или Viber. Доступ даёт только знание токена
(256 бит случайности), а GET ничего не меняет — почтовые сканеры, открывающие ссылки сами, токен не сжигают.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from alert_hub.api.idempotency import claim_idempotency_key
from alert_hub.api.schemas.reactions import LinkReactionBody, ReactionLinkCardBody, ReactionLinkResultBody
from alert_hub.api.services import ApiServices
from alert_hub.api.v1.routers.reactions import reaction_result
from alert_hub.application.use_cases.react_via_link import LinkReaction
from alert_hub.domain.alerts.statuses import Reaction

router = APIRouter(prefix="/api/v1/reaction-links", tags=["reaction-links"])

TokenPath = Path(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
NO_STORE = "no-store"
"""Карточку и ответ не кэшируют ни браузер, ни прокси: в URL секретный токен."""


async def _claim_link_key(request: Request, token: Annotated[str, TokenPath]) -> None:
    """Idempotency-Key без входа: ключ принадлежит ссылке. Повтор получит первый ответ вместе с next_token."""
    services: ApiServices = request.app.state.services
    owner = await services.identify_link.execute(token)
    await claim_idempotency_key(request, owner, services.begin_idempotent)


@router.get("/{token}", response_model=ReactionLinkCardBody, operation_id="getReactionLink")
async def get_reaction_link(request: Request, response: Response, token: str = TokenPath) -> ReactionLinkCardBody:
    """Карточка алерта: тип, рейс, время, доступные реакции; без ФИО и телефонов."""
    services: ApiServices = request.app.state.services
    card = await services.show_link.execute(token)
    response.headers["Cache-Control"] = NO_STORE
    return ReactionLinkCardBody(
        alert_type_code=card.alert_type_code,
        alert_title=card.alert_title,
        severity=card.severity.value,
        tms_trip_id=card.tms_trip_id,
        triggered_at=card.triggered_at,
        allowed_reactions=[reaction.value for reaction in card.allowed_reactions],
        expires_at=card.expires_at,
    )


@router.post("/{token}/reactions", response_model=ReactionLinkResultBody, operation_id="postReactionLinkReaction",
             dependencies=[Depends(_claim_link_key)])  # fmt: skip
async def post_reaction_link_reaction(
    body: LinkReactionBody, request: Request, response: Response, token: str = TokenPath
) -> ReactionLinkResultBody:
    """Фиксирует реакцию и тратит токен; повторное использование — 410. next_token — ссылка на следующий шаг.

    Повтор с тем же Idempotency-Key возвращает первый ответ: он мог потеряться на мобильном интернете.
    """
    services: ApiServices = request.app.state.services
    result = await services.react_via_link.execute(LinkReaction(token, Reaction(body.reaction), body.comment))
    response.headers["Cache-Control"] = NO_STORE
    base = reaction_result(result.outcome)
    return ReactionLinkResultBody(**base.model_dump(), next_token=result.next_token)
