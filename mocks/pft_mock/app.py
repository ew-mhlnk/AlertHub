"""HTTP-часть и фоновая публикация заглушки PFT.

Запуск: uvicorn pft_mock.app:app. Переменные: PFT_MOCK_RABBITMQ_URL, PFT_MOCK_READING_INTERVAL_SEC (по умолчанию 60),
PFT_MOCK_HEARTBEAT_INTERVAL_SEC (по умолчанию 30, как в ТЗ 5.1).
"""

import asyncio
import contextlib
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query

from pft_mock import messages, scenario_api
from pft_mock.registry import TELEMETRY_REQUESTS, UNITS, TelemetryRequest
from shared.clock import utc_now
from shared.publisher import ConfirmedPublisher

logger = logging.getLogger("pft_mock")


async def _publish_readings(publisher: ConfirmedPublisher, interval_sec: float) -> None:
    while True:
        # Копия списка: сценарий приёмки может добавить трекер, пока идёт публикация.
        for unit in [unit for unit in UNITS.values() if unit.auto_publish]:
            routing_key, body = unit.next_temperature(utc_now())
            await publisher.publish(routing_key, body)
        await asyncio.sleep(interval_sec)


async def _publish_heartbeat(publisher: ConfirmedPublisher, interval_sec: float) -> None:
    while True:
        await publisher.publish("pft.heartbeat", messages.heartbeat(utc_now()))
        await asyncio.sleep(interval_sec)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Подключается к брокеру и запускает публикацию, пока работает HTTP-сервер."""
    publisher = ConfirmedPublisher(os.environ["PFT_MOCK_RABBITMQ_URL"], "pft.telemetry")
    await publisher.connect()
    application.state.publisher = publisher
    tasks = [
        asyncio.create_task(_publish_readings(publisher, float(os.environ.get("PFT_MOCK_READING_INTERVAL_SEC", "60")))),
        asyncio.create_task(
            _publish_heartbeat(publisher, float(os.environ.get("PFT_MOCK_HEARTBEAT_INTERVAL_SEC", "30")))
        ),
    ]
    logger.info("pft_mock started")
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await publisher.close()


app = FastAPI(title="PFT mock", lifespan=lifespan)
app.include_router(scenario_api.router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Заглушка жива."""
    return {"status": "ok"}


@app.get("/units")
async def list_units() -> dict[str, object]:
    """Реестр трекеров (restUnitsResponse)."""
    return {
        "items": [{"unit_id": unit.unit_id, "plate": unit.plate, "sensors": ["t1", "t2"]} for unit in UNITS.values()]
    }


@app.get("/units/state")
async def units_state() -> dict[str, object]:
    """Последний seq по каждому трекеру (restUnitsStateResponse)."""
    items = []
    for unit in UNITS.values():
        last_recorded_at = unit.history[-1][1]["recorded_at"] if unit.history else None
        items.append({"unit_id": unit.unit_id, "last_seq": unit.last_seq, "last_recorded_at": last_recorded_at})
    return {"items": items}


@app.get("/units/{unit_id}/telemetry")
async def unit_telemetry(
    unit_id: str, from_seq: int = Query(ge=0), limit: int = Query(default=500, ge=1, le=1000)
) -> dict[str, object]:
    """Сообщения начиная с from_seq (restTelemetryResponse)."""
    unit = UNITS.get(unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="unit not found")
    selected = unit.messages_from(from_seq, limit + 1)
    page, rest = selected[:limit], selected[limit:]
    next_from_seq = rest[0][1]["seq"] if rest else None
    returned = tuple(int(str(body["seq"])) for _key, body in page)
    TELEMETRY_REQUESTS.append(TelemetryRequest(unit_id, from_seq, limit, returned))
    return {
        "items": [{"routing_key": routing_key, "message": body} for routing_key, body in page],
        "next_from_seq": next_from_seq,
    }
