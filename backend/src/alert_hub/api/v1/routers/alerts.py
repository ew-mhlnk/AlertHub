"""Алерты в API: список, карточка, доказательства, журнал, ручное закрытие и повтор уведомления.

ТЗ 7.1; D-2; AGENTS 4, пп. 10, 16, 29.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from alert_hub.api.alert_reads import AlertReads
from alert_hub.api.auth import require_access
from alert_hub.api.schemas.alert_pages import AlertPageBody, TimelinePageBody, alert_page, timeline_page
from alert_hub.api.schemas.alerts import AcceptedBody, AlertDetailsBody, alert_card, alert_details
from alert_hub.api.schemas.evidence import AlertEvidenceBody, alert_evidence
from alert_hub.api.schemas.list_queries import AlertListQuery, PageQuery
from alert_hub.api.schemas.reactions import ReasonBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.close_alert_manually import ManualClose
from alert_hub.application.use_cases.resend_notification import ResendRequest

router = APIRouter(prefix="/api/v1", tags=["alerts"])


@router.get("/alerts", response_model=AlertPageBody, operation_id="listAlerts")
async def list_alerts(
    query: Annotated[AlertListQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("listAlerts"))],
) -> AlertPageBody:
    """Алерты от новых к старым с фильтрами по статусу, типу, рейсу, трекеру и периоду."""
    page = await reads(request).list_alerts.execute(query.to_filter(), query.page())
    return alert_page(page)


@router.get("/alerts/{alert_id}", response_model=AlertDetailsBody, operation_id="getAlert")
async def get_alert(
    alert_id: UUID, request: Request, _caller: Annotated[Caller, Depends(require_access("getAlert"))]
) -> AlertDetailsBody:
    """Карточка с получателями, их реакциями и именами (scope alerts:read)."""
    return alert_card(await reads(request).show_alert.execute(alert_id))


@router.get("/alerts/{alert_id}/evidence", response_model=AlertEvidenceBody, operation_id="getAlertEvidence")
async def get_alert_evidence(
    alert_id: UUID, request: Request, _caller: Annotated[Caller, Depends(require_access("getAlertEvidence"))]
) -> AlertEvidenceBody:
    """Показания, на которых сработал алерт, норма из заказа и место (AGENTS 4, пп. 16, 23)."""
    return alert_evidence(await reads(request).show_evidence.execute(alert_id))


@router.get("/alerts/{alert_id}/timeline", response_model=TimelinePageBody, operation_id="getAlertTimeline")
async def get_alert_timeline(
    alert_id: UUID,
    query: Annotated[PageQuery, Query()],
    request: Request,
    _caller: Annotated[Caller, Depends(require_access("getAlertTimeline"))],
) -> TimelinePageBody:
    """Журнал алерта по времени записи (только добавление, ТЗ 6.2)."""
    return timeline_page(await reads(request).show_timeline.execute(alert_id, query.page()))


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


def _resend_target(alert_id: UUID, assignment_id: UUID) -> tuple[UUID, UUID]:
    # Оба id пути одной зависимостью: у обработчика остаётся не больше 4 аргументов (AGENTS 7.1).
    return alert_id, assignment_id


@router.post(
    "/alerts/{alert_id}/assignments/{assignment_id}/resend",
    response_model=AcceptedBody,
    status_code=202,
    operation_id="resendAssignmentNotification",
)
async def resend_notification(
    target: Annotated[tuple[UUID, UUID], Depends(_resend_target)],
    body: ReasonBody,
    request: Request,
    caller: Annotated[Caller, Depends(require_access("resendAssignmentNotification"))],
) -> AcceptedBody:
    """Ставит повторную отправку по основным каналам получателя и пишет AuditLog."""
    services: ApiServices = request.app.state.services
    alert_id, assignment_id = target
    await services.resend.execute(ResendRequest(alert_id, assignment_id, caller.actor, body.reason))
    return AcceptedBody(status="accepted")


def reads(request: Request) -> AlertReads:
    """Сценарии чтения алертов из состояния приложения."""
    services: ApiServices = request.app.state.services
    return services.reads
