"""HTTP-ручки сценария приёмки этапа 1 для автотестов и ручной проверки (только заглушка)."""

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from pft_mock.registry import TELEMETRY_REQUESTS, UNITS
from pft_mock.scenario import AcceptanceSettings, build_acceptance_plan
from shared.clock import utc_now

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


class AcceptanceRequest(BaseModel):
    """Параметры сценария; по умолчанию — как в приёмке ТЗ: 1000 сообщений, 20 пропусков, 10 дублей."""

    count: int = Field(default=1000, ge=3, le=100_000)
    skip: int = Field(default=20, ge=1)
    duplicate: int = Field(default=10, ge=0)
    seed: int = 1


@router.post("/acceptance")
async def run_acceptance(request: Request, body: AcceptanceRequest) -> dict[str, object]:
    """Создаёт новый трекер и публикует его сообщения с пропусками и дублями."""
    try:
        plan = build_acceptance_plan(AcceptanceSettings(**body.model_dump()), utc_now())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    UNITS[plan.unit.unit_id] = plan.unit
    publisher = request.app.state.publisher
    for routing_key, message in plan.publish_order:
        await publisher.publish(routing_key, message)
    return {
        "unit_id": plan.unit.unit_id,
        "message_ids": [message["message_id"] for _key, message in plan.all_messages],
        "skipped_seqs": plan.skipped_seqs,
        "duplicated_seqs": plan.duplicated_seqs,
        "published": len(plan.publish_order),
    }


@router.get("/telemetry-requests")
async def telemetry_requests(unit_id: str) -> dict[str, object]:
    """Какие REST-дозапросы GET /units/{id}/telemetry пришли по трекеру и какие seq в них отдали."""
    return {"items": [asdict(item) for item in TELEMETRY_REQUESTS if item.unit_id == unit_id]}
