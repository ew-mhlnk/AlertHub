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

from shared.clock import to_contract_time, utc_now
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
    if event == "trip.cancelled":
        snapshot = {"cancelled_at": to_contract_time(now)}
    elif event == "trip.closed":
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
    tms_trip_id: str, event: Literal["trip.opened", "trip.updated", "trip.closed", "trip.cancelled"]
) -> dict[str, object]:
    """Ручная публикация события примерного рейса (для отладки и интеграционных тестов)."""
    if tms_trip_id != SAMPLE_TRIP_ID:
        raise HTTPException(status_code=404, detail="trip not found")
    return await _publish_sample(event)


@app.get("/documents")
async def documents(
    driver: str | None = None, tractor: str | None = None, trailer: str | None = None
) -> dict[str, object]:
    """Read-only эндпоинт документов TmsBridge (contracts/tms-documents.schema.json; AGENTS 4, п. 9).

    Приёмка этапа 6: страховка прицепа просрочена (FR-5), страховка тягача истекает через 5 дней (FR-6).
    Медкомиссия водителя — дата из TSOTR без TVADOK.DAYEND (warn_days = null), действует ещё 200 дней.
    Участника, которого не передали, в ответе нет.
    """
    today = utc_now().date()
    # Участник, номер, тип документа, срок, TVADOK.DAYEND.
    samples = (
        ("driver", driver, "MED", today + timedelta(days=200), None),
        ("tractor", tractor, "INSURANCE", today + timedelta(days=5), 10),
        ("trailer", trailer, "INSURANCE", today - timedelta(days=1), 10),
    )
    items = [
        {"subject_kind": kind, "subject_id": subject_id, "document_type": document_type,
         "valid_until": valid_until.isoformat(), "warn_days": warn_days}
        for kind, subject_id, document_type, valid_until, warn_days in samples
        if subject_id
    ]  # fmt: skip
    return {"items": items}


@app.get("/document-types")
async def document_types() -> dict[str, object]:
    """Типы документов TmsBridge (contracts/tms-document-types.schema.json): по ним в консоли выбирают проверяемые."""
    names = {
        "driver": ("MED", "Водительское удостоверение", "Медицинская страховка", "Польская виза D"),
        "tractor": ("INSURANCE", "Авто-каско", "ID_телефонного_аппарата", "Свидетельство о поверке тахографа"),
        "trailer": ("INSURANCE", "Авто-каско", "ЕКМТ-сертификат пригодности к эксплуатации п/прицепов"),
    }
    items = [{"subject_kind": kind, "document_type": name} for kind, group in names.items() for name in group]
    return {"items": items}
