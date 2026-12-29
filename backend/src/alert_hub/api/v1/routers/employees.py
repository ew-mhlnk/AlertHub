"""«Мои алерты» для личного кабинета и других приложений (ТЗ 7.1; AGENTS 4, п. 21; D-19).

employee_id в пути — ID сотрудника во внешней системе system. Чужая система без alerts:read:all — 403.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.alerts import AcceptedBody
from alert_hub.api.schemas.employee_alerts import (
    EmployeeAlertDetailsBody,
    EmployeeAlertPageBody,
    EmployeeAlertSummaryBody,
    employee_alert_counts,
    employee_alert_details,
    employee_alert_page,
)
from alert_hub.api.schemas.list_queries import EmployeeAlertsQuery, EmployeeSystemQuery
from alert_hub.api.v1.routers.alerts import reads
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.employee_alerts import EmployeeRequest

router = APIRouter(prefix="/api/v1/employees/{employee_id}/alerts", tags=["employees"])

EmployeeIdPath = Annotated[str, Path(min_length=1, max_length=128)]
SystemQuery = Annotated[EmployeeSystemQuery, Query()]


@router.get("", response_model=EmployeeAlertPageBody, operation_id="listEmployeeAlerts")
async def list_employee_alerts(
    employee_id: EmployeeIdPath,
    query: Annotated[EmployeeAlertsQuery, Query()],
    request: Request,
    caller: Annotated[Caller, Depends(require_access("listEmployeeAlerts"))],
) -> EmployeeAlertPageBody:
    """Алерты сотрудника с его сроком и доступными кнопками."""
    employee = EmployeeRequest(caller, query.system, employee_id)
    return employee_alert_page(await reads(request).employee_alerts.page(employee, query.statuses(), query.page()))


@router.get("/summary", response_model=EmployeeAlertSummaryBody, operation_id="getEmployeeAlertSummary")
async def get_employee_alert_summary(
    employee_id: EmployeeIdPath,
    query: SystemQuery,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("getEmployeeAlertSummary"))],
) -> EmployeeAlertSummaryBody:
    """Счётчик «Мои тревоги» для шапки."""
    employee = EmployeeRequest(caller, query.system, employee_id)
    return employee_alert_counts(await reads(request).employee_alerts.counts(employee))


def _target(employee_id: EmployeeIdPath, alert_id: UUID, query: SystemQuery) -> tuple[str, UUID, EmployeeSystemQuery]:
    # Путь и система одной зависимостью: у обработчика остаётся не больше 4 аргументов (AGENTS 7.1).
    return employee_id, alert_id, query


Target = Annotated[tuple[str, UUID, EmployeeSystemQuery], Depends(_target)]


@router.get("/{alert_id}", response_model=EmployeeAlertDetailsBody, operation_id="getEmployeeAlert")
async def get_employee_alert(
    target: Target, request: Request, caller: Annotated[Caller, Depends(require_access("getEmployeeAlert"))]
) -> EmployeeAlertDetailsBody:
    """Карточка своего алерта. Чужой — 404."""
    employee_id, alert_id, query = target
    employee = EmployeeRequest(caller, query.system, employee_id)
    return employee_alert_details(await reads(request).employee_alerts.show(employee, alert_id))


@router.post("/{alert_id}/opened", response_model=AcceptedBody, operation_id="markEmployeeAlertOpened")
async def mark_employee_alert_opened(
    target: Target, request: Request, caller: Annotated[Caller, Depends(require_access("markEmployeeAlertOpened"))]
) -> AcceptedBody:
    """Сотрудник открыл алерт. Срок ответа от этого не меняется."""
    employee_id, alert_id, query = target
    await reads(request).employee_alerts.mark_opened(EmployeeRequest(caller, query.system, employee_id), alert_id)
    return AcceptedBody(status="accepted")
