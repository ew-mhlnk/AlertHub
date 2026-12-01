"""POST /api/v1/integrations/telegram/updates — нажатия кнопок Telegram-бота (FR-33; AGENTS 4, п. 17; D-2).

Подлинность — секрет из заголовка X-Telegram-Bot-Api-Secret-Token (задаётся при setWebhook), сравнение
через hmac.compare_digest. Ответ на нажатие отдаётся прямо в теле ответа вебхука (answerCallbackQuery).
"""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Request

from alert_hub.api.services import ApiServices
from alert_hub.api.v1.routers.messenger_buttons import press_button
from alert_hub.application.use_cases.authenticate_api_client import UnauthenticatedError
from alert_hub.domain.models.enums import IdentitySystem

router = APIRouter(prefix="/api/v1/integrations/telegram", tags=["integrations"])
START_PREFIX = "/start "


@router.post("/updates", operation_id="receiveTelegramUpdate")
async def receive_telegram_update(
    request: Request,
    update: Annotated[dict[str, Any], Body()],
    x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Обрабатывает callback_query и «/start <код>» привязки; прочие обновления принимаются и игнорируются."""
    services: ApiServices = request.app.state.services
    _check_secret(services.messengers.telegram_secret_token, x_telegram_bot_api_secret_token)
    link_reply = await _start_command(services, update.get("message"))
    if link_reply is not None:
        return link_reply
    return await _button(services, update.get("callback_query"))


async def _button(services: ApiServices, callback: object) -> dict[str, Any]:
    if not isinstance(callback, dict):
        return {}
    sender = callback.get("from") or {}
    data, callback_id = callback.get("data"), callback.get("id")
    if not isinstance(data, str) or "id" not in sender or callback_id is None:
        return {}
    answer = await press_button(services.react_via_messenger, IdentitySystem.TELEGRAM, str(sender["id"]), data)
    if answer is None:
        return {}
    return {"method": "answerCallbackQuery", "callback_query_id": str(callback_id), "text": answer}


async def _start_command(services: ApiServices, message: object) -> dict[str, Any] | None:
    """«/start <код>» по ссылке привязки из консоли: привязывает чат к сотруднику и отвечает в чат."""
    if services.console is None or not isinstance(message, dict):
        return None
    text, chat = message.get("text"), message.get("chat") or {}
    if not isinstance(text, str) or not text.startswith(START_PREFIX) or "id" not in chat:
        return None
    code = text.removeprefix(START_PREFIX).strip()
    reply = await services.console.employees.consume_link.execute(code, str(chat["id"]))
    return {"method": "sendMessage", "chat_id": chat["id"], "text": reply}


def _check_secret(expected: str | None, received: str | None) -> None:
    if expected is None or received is None or not hmac.compare_digest(expected.encode(), received.encode()):
        raise UnauthenticatedError("Неверный секрет вебхука Telegram")
