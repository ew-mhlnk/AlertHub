"""Сотрудники в консоли: поиск, отключение каналов, привязка ID и ссылка привязки Telegram (ТЗ 5.9)."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.console import (
    EmployeeBody,
    EmployeeChannelsBody,
    EmployeeListQuery,
    EmployeePageBody,
    IdentityLinkBody,
    MessengerLinkBody,
    MessengerLinkRequestBody,
    PositionListBody,
    employee_body,
    employee_page,
    position_list,
)
from alert_hub.api.v1.routers.console_access import console
from alert_hub.application.ports.callers import Caller
from alert_hub.domain.models.enums import IdentitySystem

router = APIRouter(prefix="/api/v1", tags=["employees"])
Path = "/employees/{employee_id}"


@router.get("/employees", response_model=EmployeePageBody, operation_id="listEmployees")
async def list_employees(
    query: Annotated[EmployeeListQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listEmployees"))],
) -> EmployeePageBody:
    """Сотрудники с контактами, привязками и отключёнными каналами."""
    return employee_page(await console(request).employees.list_employees.execute(query.query()))


@router.get("/positions", response_model=PositionListBody, operation_id="listPositions")
async def list_positions(
    request: Request, _caller: Annotated[Caller, Depends(require_access("listPositions"))]
) -> PositionListBody:
    """Должности работающих сотрудников: из них администратор собирает роль (D-16)."""
    return position_list(await console(request).employees.list_positions.execute())


@router.put(f"{Path}/notifications", response_model=EmployeeBody, operation_id="setEmployeeNotifications")
async def set_employee_notifications(
    employee_id: UUID,
    body: EmployeeChannelsBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("setEmployeeNotifications"))],
) -> EmployeeBody:
    """По отключённым каналам сотруднику не слать; если все отключены — уведомления ему не идут."""
    service = console(request).employees.set_channels
    return employee_body(await service.execute(employee_id, frozenset(body.muted_channels), body.reason, caller.actor))


@router.post(f"{Path}/identities", response_model=EmployeeBody, operation_id="linkEmployeeIdentity")
async def link_employee_identity(
    employee_id: UUID,
    body: IdentityLinkBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("linkEmployeeIdentity"))],
) -> EmployeeBody:
    """Привязывает ID во внешней системе (занятый другим сотрудником — 409)."""
    service = console(request).employees.link_identity
    return employee_body(await service.execute(employee_id, body.system, body.external_id.strip(), caller.actor))


@dataclass(frozen=True, slots=True)
class UnlinkTarget:
    """Что отвязать: сотрудник и система из пути, необязательный external_id из запроса."""

    employee_id: UUID
    system: IdentitySystem
    external_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None


@router.delete(f"{Path}/identities/{{system}}", response_model=EmployeeBody, operation_id="unlinkEmployeeIdentity")
async def unlink_employee_identity(
    target: Annotated[UnlinkTarget, Depends()],
    request: Request,
    caller: Annotated[Caller, Depends(require_access("unlinkEmployeeIdentity"))],
) -> EmployeeBody:
    """Отвязывает один ID сотрудника (external_id) или, без параметра, все его ID в системе."""
    service = console(request).employees.unlink_identity
    return employee_body(await service.execute(target.employee_id, target.system, caller.actor, target.external_id))


@router.post(f"{Path}/messenger-links", response_model=MessengerLinkBody, status_code=201,
             operation_id="createMessengerLink")  # fmt: skip
async def create_messenger_link(
    employee_id: UUID,
    _body: MessengerLinkRequestBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("createMessengerLink"))],
) -> MessengerLinkBody:
    """Одноразовая ссылка на бота: сотрудник открывает её, и Telegram привязывается сам."""
    link = await console(request).employees.create_link.execute(employee_id, caller.actor)
    return MessengerLinkBody(url=link.url, expires_at=link.expires_at)
