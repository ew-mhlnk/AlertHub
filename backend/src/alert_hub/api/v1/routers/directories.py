"""Справочники: /api/v1/directories (FR-11; AGENTS 4, п. 22). Изменения — в DirectoryRevision.

Читать могут администратор и аудитор, менять — только администратор (x-console-roles) или клиент API со scope
directories:manage. PUT требует If-Match с ревизией из ETag, поэтому два администратора не затрут правки друг друга.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.directories import (
    DirectoryBody,
    DirectoryListBody,
    DirectoryReplaceBody,
    directory_body,
    directory_name,
    etag,
    expected_revision,
    head_body,
)
from alert_hub.api.services import ApiServices, DirectoryServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.directories import DirectoryChange, DirectoryContent

router = APIRouter(prefix="/api/v1", tags=["directories"])


@router.get("/directories", response_model=DirectoryListBody, operation_id="listDirectories")
async def list_directories(
    request: Request, _caller: Annotated[Caller, Depends(require_access("listDirectories"))]
) -> DirectoryListBody:
    """Справочники и их текущие ревизии."""
    heads = await directories(request).list_directories.execute()
    return DirectoryListBody(items=[head_body(head) for head in heads])


@router.get("/directories/{name}", response_model=DirectoryBody, operation_id="getDirectory")
async def get_directory(
    name: str, request: Request, _caller: Annotated[Caller, Depends(require_access("getDirectory"))]
) -> JSONResponse:
    """Записи справочника; ETag — ревизия для If-Match."""
    content = await directories(request).get_directory.execute(directory_name(name))
    return _with_etag(content)


@router.put("/directories/{name}", response_model=DirectoryBody, operation_id="replaceDirectory")
async def replace_directory(
    name: str, body: DirectoryReplaceBody, request: Request,
    caller: Annotated[Caller, Depends(require_access("replaceDirectory"))],
) -> JSONResponse:  # fmt: skip
    """Новая ревизия справочника; действует только на новые алерты и задачи. If-Match — ревизия из ETag."""
    revision = expected_revision(request.headers.get("If-Match"))
    change = DirectoryChange(directory_name(name), revision, body.reason, body.items)
    return _with_etag(await directories(request).replace_directory.execute(change, caller.actor))


def _with_etag(content: DirectoryContent) -> JSONResponse:
    body = directory_body(content).model_dump(mode="json")
    return JSONResponse(content=body, headers={"ETag": etag(content.head.revision)})


def directories(request: Request) -> DirectoryServices:
    """Сценарии справочников (роутер подключается только вместе с ними)."""
    services: ApiServices = request.app.state.services
    if services.admin is None or services.admin.directories is None:
        raise RuntimeError("Сценарии справочников не собраны")
    return services.admin.directories
