"""POST /api/v1/events — приём события от любой системы в едином формате (ТЗ 7.1; AGENTS 4, п. 13).

Повтор с тем же (source, event_id) отвечает 202 с duplicate = true и ничего не меняет (NFR-2).
Неизвестный тип или неподходящие данные — 422 invalid_event: событие не принимается молча.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.events import EventAcceptedBody, EventBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.external_events import ExternalEvent

router = APIRouter(prefix="/api/v1", tags=["events"])


@router.post("/events", response_model=EventAcceptedBody, status_code=202, operation_id="postEvent")
async def post_event(
    body: EventBody, request: Request, caller: Annotated[Caller, Depends(require_access("postEvent"))]
) -> EventAcceptedBody:
    """Применяет событие обработчиком его типа ровно один раз."""
    services: ApiServices = request.app.state.services
    event = ExternalEvent(
        event_id=body.event_id,
        source=body.source,
        type=body.type,
        occurred_at=body.occurred_at,
        subject_kind=body.subject.kind,
        subject_id=body.subject.id,
        payload=body.payload,
    )
    accepted = await services.accept_event.execute(event, caller.actor)
    return EventAcceptedBody(event_id=accepted.event_id, duplicate=accepted.duplicate)
