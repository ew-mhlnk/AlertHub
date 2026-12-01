"""Доступ к консоли: кто вошёл (GET /console/me) и роли пользователей (GET/PUT /console-users)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from alert_hub.api.auth import BEARER_PREFIX, require_access
from alert_hub.api.console_services import ConsoleServices
from alert_hub.api.schemas.console import (
    ConsoleProfileBody,
    ConsoleUserBody,
    ConsoleUserListBody,
    ConsoleUserRolesBody,
    console_user_body,
)
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.console_users import RoleChange

router = APIRouter(prefix="/api/v1", tags=["console"])


@router.get("/console/me", response_model=ConsoleProfileBody, operation_id="getConsoleProfile")
async def get_console_profile(
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("getConsoleProfile"))],
    authorization: Annotated[str, Header()],
) -> ConsoleProfileBody:
    """Роли, по которым консоль решает, какие разделы показать (права всё равно проверяет API)."""
    services: ApiServices = request.app.state.services
    user = await services.authenticate_console.user(authorization.removeprefix(BEARER_PREFIX).strip())
    return ConsoleProfileBody(subject=user.subject, name=user.name, roles=sorted(user.roles))


@router.get("/console-users", response_model=ConsoleUserListBody, operation_id="listConsoleUsers")
async def list_console_users(
    request: Request, _caller: Annotated[Caller, Depends(require_access("listConsoleUsers"))]
) -> ConsoleUserListBody:
    """Пользователи, которые хотя бы раз входили или которым выдали роли."""
    users = await console(request).list_users.execute()
    return ConsoleUserListBody(items=[console_user_body(user) for user in users])


@router.put("/console-users/{subject}", response_model=ConsoleUserBody, operation_id="setConsoleUserRoles")
async def set_console_user_roles(
    subject: str,
    body: ConsoleUserRolesBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("setConsoleUserRoles"))],
) -> ConsoleUserBody:
    """Выдаёт или забирает роли; действуют со следующего запроса пользователя."""
    change = RoleChange(subject, body.display_name, frozenset(body.roles), body.reason)
    user = await console(request).set_roles.execute(change, caller.actor)
    return console_user_body(user)


def console(request: Request) -> ConsoleServices:
    """Сценарии консоли (роутер подключается только вместе с ними)."""
    services: ApiServices = request.app.state.services
    if services.console is None:
        raise RuntimeError("Сценарии консоли не собраны")
    return services.console
