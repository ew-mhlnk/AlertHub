"""Разбор DLQ дежурным: /api/v1/dlq/messages (AGENTS 4, п. 29; docs/runbooks «растёт DLQ»)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.admin import DlqMessageBody, DlqPageBody, dlq_message_body, dlq_page
from alert_hub.api.schemas.list_queries import SortedPageQuery
from alert_hub.api.schemas.reactions import ReasonBody
from alert_hub.api.v1.routers.api_clients import admin
from alert_hub.application.ports.admin import DlqSort, DlqStatus
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.resolve_dlq_message import DlqDecision

router = APIRouter(prefix="/api/v1", tags=["admin"])


class DlqListQuery(SortedPageQuery):
    """Фильтр по состоянию, сортировка и страница."""

    sort: DlqSort | None = None
    status: DlqStatus | None = None


@router.get("/dlq/messages", response_model=DlqPageBody, operation_id="listDlqMessages")
async def list_dlq_messages(
    query: Annotated[DlqListQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listDlqMessages"))],
) -> DlqPageBody:
    """Сообщения от новых к старым."""
    return dlq_page(await admin(request).list_dlq_messages.execute(query.status, query.page()))


@router.post("/dlq/messages/{dlq_message_id}/replay", response_model=DlqMessageBody, status_code=202,
             operation_id="replayDlqMessage")  # fmt: skip
async def replay_dlq_message(
    dlq_message_id: UUID,
    body: ReasonBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("replayDlqMessage"))],
) -> DlqMessageBody:
    """Возвращает сообщение в его очередь (после исправления причины)."""
    decision = DlqDecision(dlq_message_id, DlqStatus.REPLAYED, caller.actor, body.reason)
    return dlq_message_body(await admin(request).resolve_dlq_message.execute(decision))


@router.post("/dlq/messages/{dlq_message_id}/discard", response_model=DlqMessageBody, operation_id="discardDlqMessage")
async def discard_dlq_message(
    dlq_message_id: UUID,
    body: ReasonBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("discardDlqMessage"))],
) -> DlqMessageBody:
    """Отмечает сообщение выброшенным: оно остаётся в таблице для разбора."""
    decision = DlqDecision(dlq_message_id, DlqStatus.DISCARDED, caller.actor, body.reason)
    return dlq_message_body(await admin(request).resolve_dlq_message.execute(decision))
