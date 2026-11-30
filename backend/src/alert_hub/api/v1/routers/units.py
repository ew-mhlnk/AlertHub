"""PUT /api/v1/units/{unit_id}/maintenance — режим обслуживания трекера (FR-16; D-2; AGENTS 4, п. 12)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request

from alert_hub.api.auth import require_scope
from alert_hub.api.schemas.units import MaintenanceRequestBody, UnitMaintenanceBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.use_cases.set_unit_maintenance import MaintenanceChange
from alert_hub.domain.journal.timeline import Actor, ActorType
from alert_hub.domain.liveness.maintenance import MaintenanceRequest

router = APIRouter(prefix="/api/v1", tags=["units"])

UnitIdPath = Annotated[str, Path(min_length=1, max_length=64)]


@router.put("/units/{unit_id}/maintenance", response_model=UnitMaintenanceBody, operation_id="setUnitMaintenance")
async def set_unit_maintenance(
    unit_id: UnitIdPath,
    body: MaintenanceRequestBody,
    request: Request,
    client: Annotated[ApiClient, Depends(require_scope("units:manage"))],
) -> UnitMaintenanceBody:
    """В режиме обслуживания трекер не контролируется по FR-8, FR-9. Каждое изменение — в AuditLog."""
    services: ApiServices = request.app.state.services
    maintenance = MaintenanceRequest(unit_id, body.enabled, body.reason, body.until)
    state = await services.set_maintenance.execute(
        MaintenanceChange(maintenance, Actor(ActorType.API_CLIENT, str(client.id)))
    )
    return UnitMaintenanceBody(unit_id=state.unit_id, maintenance_mode=state.enabled, maintenance_until=state.until)
