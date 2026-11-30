"""Эндпоинты в форме настоящих API каналов: Telegram Bot API, Viber REST Bot API, REST TruckOffice.

Alert Hub ходит сюда теми же адаптерами, что и в production; меняется только базовый адрес.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Body, Header
from fastapi.responses import JSONResponse

from channels_mock.inbox import INBOX

router = APIRouter()
VIBER_RECEIVER_NOT_REGISTERED = 5


@router.post("/telegram/bot{token}/sendMessage")
async def telegram_send_message(token: str, body: Annotated[dict[str, Any], Body()]) -> JSONResponse:
    """sendMessage: {ok: true, result: {message_id}} или ошибка в формате Bot API."""
    failure = INBOX.planned_failure("telegram")
    if failure is not None:
        return JSONResponse({"ok": False, "error_code": failure, "description": "mock failure"}, status_code=failure)
    number = INBOX.accept("telegram", {"token_present": bool(token), "body": body})
    return JSONResponse({"ok": True, "result": {"message_id": number, "chat": {"id": body.get("chat_id")}}})


@router.post("/viber/send_message")
async def viber_send_message(
    body: Annotated[dict[str, Any], Body()], x_viber_auth_token: Annotated[str | None, Header()] = None
) -> JSONResponse:
    """send_message: HTTP 200 и status 0 при успехе; ошибка — ненулевой status, как у Viber."""
    if not x_viber_auth_token:
        return JSONResponse({"status": 2, "status_message": "invalidAuthToken"})
    failure = INBOX.planned_failure("viber")
    if failure is not None:
        status = VIBER_RECEIVER_NOT_REGISTERED if failure < 500 else 1
        return JSONResponse({"status": status, "status_message": "mock failure"})
    number = INBOX.accept("viber", {"body": body})
    return JSONResponse({"status": 0, "status_message": "ok", "message_token": number})


@router.post("/truckoffice/notifications")
async def truckoffice_notification(
    body: Annotated[dict[str, Any], Body()],
    x_api_key: Annotated[str | None, Header()] = None,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    """Уведомление водителю в TruckOffice."""
    if not x_api_key:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    failure = INBOX.planned_failure("truckoffice")
    if failure is not None:
        return JSONResponse({"error": "mock failure"}, status_code=failure)
    number = INBOX.accept("truckoffice", {"idempotency_key": idempotency_key, "body": body})
    return JSONResponse({"id": number}, status_code=201)
