"""Принимает сообщения «каналов» и хранит их в памяти, чтобы тесты могли проверить доставку (NFR-11).

Запуск: uvicorn channels_mock.app:app. POST /{channel}/messages — принять, GET /{channel}/messages — посмотреть.
"""

from typing import Literal

from fastapi import FastAPI, Request

ChannelName = Literal["telegram", "viber", "truckoffice", "webhook"]
INBOX: dict[str, list[dict[str, object]]] = {}

app = FastAPI(title="Channels mock")


@app.get("/health")
async def health() -> dict[str, str]:
    """Заглушка жива."""
    return {"status": "ok"}


@app.post("/{channel}/messages")
async def receive(channel: ChannelName, request: Request) -> dict[str, object]:
    """Сохраняет тело и заголовки запроса как «доставленное» сообщение."""
    body = await request.json()
    INBOX.setdefault(channel, []).append({"headers": dict(request.headers), "body": body})
    return {"ok": True, "message_number": len(INBOX[channel])}


@app.get("/{channel}/messages")
async def inbox(channel: ChannelName) -> dict[str, object]:
    """Все сообщения, принятые каналом."""
    return {"items": INBOX.get(channel, [])}


@app.delete("/{channel}/messages")
async def clear(channel: ChannelName) -> dict[str, bool]:
    """Очищает ящик канала между тестами."""
    INBOX.pop(channel, None)
    return {"ok": True}
