"""POST /api/v1/integrations/viber/callback — нажатия кнопок Viber (FR-33; AGENTS 4, п. 17; D-2).

Подлинность — X-Viber-Content-Signature: HMAC-SHA256 тела запроса токеном бота, сравнение через
hmac.compare_digest. Кнопка клавиатуры присылает событие message с текстом = данным кнопки.
"""

import hashlib
import hmac
import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request

from alert_hub.api.services import ApiServices
from alert_hub.api.v1.routers.messenger_buttons import press_button
from alert_hub.application.use_cases.authenticate_api_client import UnauthenticatedError
from alert_hub.domain.models.enums import IdentitySystem

router = APIRouter(prefix="/api/v1/integrations/viber", tags=["integrations"])


@router.post("/callback", operation_id="receiveViberCallback")
async def receive_viber_callback(
    request: Request, x_viber_content_signature: Annotated[str | None, Header()] = None
) -> dict[str, Any]:
    """Обрабатывает событие message; служебные события (webhook, subscribed, delivered) — просто 200."""
    services: ApiServices = request.app.state.services
    body = await request.body()
    _check_signature(services.messengers.viber_auth_token, body, x_viber_content_signature)
    event = _json(body)
    if event.get("event") != "message":
        return {}
    sender = event.get("sender") or {}
    message = event.get("message") or {}
    data = message.get("text")
    if not isinstance(data, str) or "id" not in sender:
        return {}
    await press_button(services.react_via_messenger, IdentitySystem.VIBER, str(sender["id"]), data)
    return {}


def _check_signature(token: str | None, body: bytes, signature: str | None) -> None:
    if token is None or signature is None:
        raise UnauthenticatedError("Нет подписи Viber")
    expected = hmac.new(token.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.lower()):
        raise UnauthenticatedError("Неверная подпись Viber")


def _json(body: bytes) -> dict[str, Any]:
    try:
        parsed = json.loads(body)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}
