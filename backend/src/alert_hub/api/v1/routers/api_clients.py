"""Клиенты API для администратора: /api/v1/api-clients (ТЗ 7.2; AGENTS 4, п. 21). Все изменения — в AuditLog."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.admin import (
    ApiClientCreateBody,
    ApiClientCreatedBody,
    ApiClientPageBody,
    api_client_body,
    api_client_page,
)
from alert_hub.api.schemas.list_queries import PageQuery
from alert_hub.api.services import AdminServices, ApiServices
from alert_hub.application.ports.callers import Caller

router = APIRouter(prefix="/api/v1", tags=["admin"])


@router.get("/api-clients", response_model=ApiClientPageBody, operation_id="listApiClients")
async def list_api_clients(
    query: Annotated[PageQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listApiClients"))],
) -> ApiClientPageBody:
    """Клиенты от новых к старым, без ключей."""
    return api_client_page(await admin(request).list_api_clients.execute(query.page()))


@router.post("/api-clients", response_model=ApiClientCreatedBody, status_code=201, operation_id="createApiClient")
async def create_api_client(
    body: ApiClientCreateBody, request: Request, caller: Annotated[Caller, Depends(require_access("createApiClient"))]
) -> ApiClientCreatedBody:
    """Выдаёт ключ; он показывается только в этом ответе."""
    issued = await admin(request).create_api_client.execute(body.to_new(), caller.actor)
    return ApiClientCreatedBody(**api_client_body(issued.client).model_dump(), api_key=issued.api_key)


@router.delete("/api-clients/{client_id}", status_code=204, operation_id="deactivateApiClient")
async def deactivate_api_client(
    client_id: UUID, request: Request, caller: Annotated[Caller, Depends(require_access("deactivateApiClient"))]
) -> Response:
    """Отключает клиента: его ключ сразу перестаёт приниматься."""
    await admin(request).deactivate_api_client.execute(client_id, caller.actor)
    return Response(status_code=204)


def admin(request: Request) -> AdminServices:
    """Сценарии админ-API из состояния приложения (роутеры подключаются только вместе с ними)."""
    services: ApiServices = request.app.state.services
    if services.admin is None:
        raise RuntimeError("Админ-API не собрано")
    return services.admin
