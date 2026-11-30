"""GET /api/v1/employees/{employee_id}/alerts — «мои алерты» для встраивания в приложения (ТЗ 7.1; AGENTS 4, п. 21)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.alert_pages import AlertPageBody, alert_page
from alert_hub.api.schemas.list_queries import EmployeeAlertsQuery
from alert_hub.api.v1.routers.alerts import reads
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.list_employee_alerts import EmployeeAlertsRequest

router = APIRouter(prefix="/api/v1", tags=["employees"])

EmployeeIdPath = Annotated[str, Path(min_length=1, max_length=128)]


@router.get("/employees/{employee_id}/alerts", response_model=AlertPageBody, operation_id="listEmployeeAlerts")
async def list_employee_alerts(
    employee_id: EmployeeIdPath,
    query: Annotated[EmployeeAlertsQuery, Query()],
    request: Request,
    caller: Annotated[Caller, Depends(require_access("listEmployeeAlerts"))],
) -> AlertPageBody:
    """employee_id — ID сотрудника во внешней системе system. Чужая система без alerts:read:all — 403."""
    alerts_request = EmployeeAlertsRequest(caller, query.system, employee_id, query.statuses(), query.page())
    return alert_page(await reads(request).list_employee_alerts.execute(alerts_request))
