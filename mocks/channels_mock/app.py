"""Заглушка каналов доставки: API в форме Telegram, Viber, TruckOffice и SMTP-сервер (NFR-11, NFR-12).

Запуск: uvicorn channels_mock.app:app. Письма принимает SMTP на порту CHANNELS_MOCK_SMTP_PORT (2525).
GET /{channel}/messages — принятые сообщения, DELETE — очистить, POST /control/failures — запланировать сбой.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from channels_mock.bots import router as bots_router
from channels_mock.inbox import INBOX, Failure
from channels_mock.smtp_server import start_smtp_server

ChannelName = Literal["mail", "telegram", "viber", "truckoffice", "webhook"]


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """SMTP-сервер живёт вместе с HTTP-приложением; порт 0 в окружении — SMTP выключен."""
    port = int(os.environ.get("CHANNELS_MOCK_SMTP_PORT", "2525"))
    server = await start_smtp_server("0.0.0.0", port) if port else None
    yield
    if server is not None:
        server.close()
        await server.wait_closed()


app = FastAPI(title="Channels mock", lifespan=lifespan)
app.include_router(bots_router)


class FailureRequest(BaseModel):
    """Сбой: канал, код ответа (5xx — временный, 4xx — постоянный) и на сколько запросов."""

    channel: ChannelName
    status_code: int = Field(ge=400, le=599)
    times: int = Field(ge=1, le=100)


@app.get("/health")
async def health() -> dict[str, str]:
    """Заглушка жива."""
    return {"status": "ok"}


@app.post("/control/failures")
async def plan_failure(request: FailureRequest) -> dict[str, bool]:
    """Следующие times запросов канала завершатся ошибкой status_code."""
    INBOX.failures[request.channel] = Failure(request.status_code, request.times)
    return {"ok": True}


@app.get("/{channel}/messages")
async def inbox(channel: ChannelName) -> dict[str, object]:
    """Все сообщения, принятые каналом."""
    return {"items": INBOX.messages.get(channel, [])}


@app.delete("/{channel}/messages")
async def clear(channel: ChannelName) -> dict[str, bool]:
    """Очищает ящик и сбои канала между тестами."""
    INBOX.clear(channel)
    return {"ok": True}
