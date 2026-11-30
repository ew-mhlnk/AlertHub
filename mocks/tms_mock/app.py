"""HTTP-часть заглушки TmsBridge: публикует пример рейса и отдаёт документы.

Запуск: uvicorn tms_mock.app:app. Переменная: TMS_MOCK_RABBITMQ_URL.
"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException

from shared.clock import utc_now
from shared.publisher import ConfirmedPublisher
from tms_mock.events import sample_trip_snapshot, trip_event

logger = logging.getLogger("tms_mock")
SAMPLE_TRIP_ID = "900001"
STATE: dict[str, ConfirmedPublisher] = {}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Подключается к брокеру и сразу публикует trip.opened для примерного рейса."""
    publisher = ConfirmedPublisher(os.environ["TMS_MOCK_RABBITMQ_URL"], "tms.events")
    await publisher.connect()
    STATE["publisher"] = publisher
    await _publish_sample("trip.opened")
    logger.info("tms_mock started")
    yield
    await publisher.close()


app = FastAPI(title="TmsBridge mock", lifespan=lifespan)


async def _publish_sample(event: str) -> dict[str, object]:
    now = utc_now()
    snapshot = sample_trip_snapshot(planned_start=now - timedelta(hours=1))
    if event == "trip.closed":
        snapshot = {**snapshot, "status": 2, "closed_at": snapshot["planned_end"]}
    body = trip_event(event, SAMPLE_TRIP_ID, snapshot, changed_at=now)
    await STATE["publisher"].publish(event, body)
    return body


@app.get("/health")
async def health() -> dict[str, str]:
    """Заглушка жива."""
    return {"status": "ok"}


@app.post("/trips/{tms_trip_id}/events/{event}")
async def emit_trip_event(
    tms_trip_id: str, event: Literal["trip.opened", "trip.updated", "trip.closed"]
) -> dict[str, object]:
    """Ручная публикация события примерного рейса (для отладки и интеграционных тестов)."""
    if tms_trip_id != SAMPLE_TRIP_ID:
        raise HTTPException(status_code=404, detail="trip not found")
    return await _publish_sample(event)


@app.get("/documents")
async def documents(driver: str, tractor: str, trailer: str) -> dict[str, object]:
    """Read-only эндпоинт документов TmsBridge (AGENTS 4, п. 9). Страховка прицепа просрочена — для этапа 6."""
    today = utc_now().date()
    return {
        "items": [
            {
                "subject_kind": "driver",
                "subject_id": driver,
                "document_type": "MED",
                "valid_until": str(today + timedelta(days=200)),
                "warn_days": 14,
            },
            {
                "subject_kind": "tractor",
                "subject_id": tractor,
                "document_type": "INSURANCE",
                "valid_until": str(today + timedelta(days=5)),
                "warn_days": 10,
            },
            {
                "subject_kind": "trailer",
                "subject_id": trailer,
                "document_type": "INSURANCE",
                "valid_until": str(today - timedelta(days=1)),
                "warn_days": 10,
            },
        ]
    }
