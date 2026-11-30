"""POST /api/v1/alerts/{alert_id}/reactions — реакция сотрудника через REST (FR-31, FR-33, FR-35; пример 7.3)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_scope
from alert_hub.api.schemas.reactions import EmployeeRefBody, ReactionRequestBody, ReactionResultBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.use_cases.react_via_api import ApiReaction, EmployeeRef
from alert_hub.application.use_cases.record_reaction import ReactionOutcome
from alert_hub.domain.alerts.statuses import Reaction
from alert_hub.domain.models.enums import IdentitySystem

router = APIRouter(prefix="/api/v1", tags=["reactions"])


@router.post("/alerts/{alert_id}/reactions", response_model=ReactionResultBody, operation_id="postAlertReaction")
async def post_alert_reaction(
    alert_id: UUID,
    body: ReactionRequestBody,
    request: Request,
    client: Annotated[ApiClient, Depends(require_scope("reactions:write"))],
) -> ReactionResultBody:
    """Сотрудник должен быть получателем алерта, а его система — системой клиента (AGENTS 4, п. 21)."""
    services: ApiServices = request.app.state.services
    reaction = ApiReaction(
        alert_id=alert_id,
        employee=_ref(body.employee_ref),
        reaction=Reaction(body.reaction),
        client=client,
        comment=body.comment,
        reassign_to=None if body.reassign_to is None else _ref(body.reassign_to),
    )
    return reaction_result(await services.react_via_api.execute(reaction))


def reaction_result(outcome: ReactionOutcome) -> ReactionResultBody:
    """Ответ ReactionResult."""
    return ReactionResultBody(
        alert_id=outcome.alert_id,
        assignment_id=outcome.assignment_id,
        assignment_status=outcome.assignment_status.value,
        alert_status=outcome.alert_status.value,
    )


def _ref(body: EmployeeRefBody) -> EmployeeRef:
    return EmployeeRef(IdentitySystem(body.system), body.external_id)
