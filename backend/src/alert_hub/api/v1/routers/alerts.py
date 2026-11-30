"""POST /api/v1/alerts/{alert_id}/close — ручное закрытие с причиной (AGENTS 4, п. 10; D-2)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_scope
from alert_hub.api.schemas.alerts import AlertDetailsBody, alert_details
from alert_hub.api.schemas.reactions import ReasonBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.use_cases.close_alert_manually import ManualClose
from alert_hub.domain.journal.timeline import Actor, ActorType

router = APIRouter(prefix="/api/v1", tags=["alerts"])


@router.post("/alerts/{alert_id}/close", response_model=AlertDetailsBody, operation_id="closeAlertManually")
async def close_alert(
    alert_id: UUID,
    body: ReasonBody,
    request: Request,
    client: Annotated[ApiClient, Depends(require_scope("alerts:close"))],
) -> AlertDetailsBody:
    """Пишет closed_manually и AuditLog; статус выводится из журнала как resolved с resolution = manual."""
    services: ApiServices = request.app.state.services
    actor = Actor(ActorType.API_CLIENT, str(client.id))
    closed = await services.close_alert.execute(ManualClose(alert_id, actor, body.reason))
    return alert_details(closed.alert, list(closed.assignments))
