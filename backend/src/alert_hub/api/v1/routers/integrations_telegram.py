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


@router.post("/updates", operation_id="receiveTelegramUpdate")
async def receive_telegram_update(
    request: Request,
    update: Annotated[dict[str, Any], Body()],
    x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Обрабатывает callback_query; прочие обновления принимаются и игнорируются."""
    services: ApiServices = request.app.state.services
    _check_secret(services.messengers.telegram_secret_token, x_telegram_bot_api_secret_token)
    callback = update.get("callback_query")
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


def _check_secret(expected: str | None, received: str | None) -> None:
    if expected is None or received is None or not hmac.compare_digest(expected.encode(), received.encode()):
        raise UnauthenticatedError("Неверный секрет вебхука Telegram")
