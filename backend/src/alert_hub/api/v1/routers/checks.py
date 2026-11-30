"""POST /api/v1/checks/trip — синхронная проверка документов перед рейсом (FR-20, FR-21; ТЗ 7.1; AGENTS 4, п. 9).

Источник документов недоступен — 503 documents_unavailable (перевод ошибки в api/errors.py) и TECH-DOCS.
Idempotency-Key для всех POST подключается на этапе 7; повторный вызов и так не создаёт второй алерт (FR-14).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_scope
from alert_hub.api.schemas.checks import DocumentProblemBody, TripCheckRequestBody, TripCheckResultBody
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.ports.documents import DocumentsQuery
from alert_hub.application.use_cases.check_trip_documents import DocumentCheckOutcome, DocumentCheckRequest
from alert_hub.application.use_cases.record_document_findings import CheckTrigger
from alert_hub.domain.journal.timeline import Actor, ActorType

router = APIRouter(prefix="/api/v1", tags=["checks"])


@router.post("/checks/trip", response_model=TripCheckResultBody, operation_id="checkTrip")
async def check_trip(
    body: TripCheckRequestBody,
    request: Request,
    client: Annotated[ApiClient, Depends(require_scope("checks:write"))],
) -> TripCheckResultBody:
    """Возвращает список проблем; при проблемах одновременно создаётся алерт (FR-21)."""
    services: ApiServices = request.app.state.services
    if services.check_trip is None:
        raise RuntimeError("Проверка документов не собрана: роутер подключается только вместе с ней")
    check = DocumentCheckRequest(
        query=DocumentsQuery(body.driver_tms_employee_id, body.tractor_id, body.trailer_id),
        trigger=CheckTrigger.API,
        tms_trip_id=body.tms_trip_id,
        planned_start=body.planned_start,
        actor=Actor(ActorType.API_CLIENT, str(client.id)),
    )
    return _result(await services.check_trip.execute(check))


def _result(outcome: DocumentCheckOutcome) -> TripCheckResultBody:
    problems = [
        DocumentProblemBody(
            subject_kind=problem.record.subject_kind.value,
            subject_id=problem.record.subject_id,
            document_type=problem.record.document_type,
            valid_until=problem.record.valid_until,
            problem=problem.kind.value,
        )
        for problem in outcome.problems
    ]
    return TripCheckResultBody(ok=not problems, problems=problems, alert_id=outcome.alert_id)
