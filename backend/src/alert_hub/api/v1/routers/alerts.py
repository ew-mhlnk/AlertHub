"""POST /api/v1/alerts/{alert_id}/close — ручное закрытие с причиной (AGENTS 4, п. 10; D-2)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.alerts import AlertDetailsBody, alert_details
from alert_hub.api.schemas.reactions import ReasonBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.close_alert_manually import ManualClose

router = APIRouter(prefix="/api/v1", tags=["alerts"])


@router.post("/alerts/{alert_id}/close", response_model=AlertDetailsBody, operation_id="closeAlertManually")
async def close_alert(
    alert_id: UUID,
    body: ReasonBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("closeAlertManually"))],
) -> AlertDetailsBody:
    """Пишет closed_manually и AuditLog; статус выводится из журнала как resolved с resolution = manual."""
    services: ApiServices = request.app.state.services
    closed = await services.close_alert.execute(ManualClose(alert_id, caller.actor, body.reason))
    return alert_details(closed.alert, list(closed.assignments))
