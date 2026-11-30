"""Middleware: сохраняет первый ответ под Idempotency-Key (ТЗ 7.2; NFR-2; AGENTS 4, п. 25).

Ключ занимает require_access (api/idempotency.py) и отмечает это в request.state. Здесь, после обработчика,
ответ читается целиком, сохраняется и отдаётся клиенту как есть. Запросы без заявки проходят без изменений.
Подключается раньше trace_id_middleware: последний добавленный middleware — внешний, поэтому trace_id уже привязан.
"""

import json
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from alert_hub.api.idempotency import STATE_FIELD
from alert_hub.application.ports.idempotency import IdempotencyClaim, StoredResponse
from alert_hub.application.use_cases.finish_idempotent_request import FinishIdempotentRequest


async def idempotency_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Обёртка обработчика: сохранить ответ или освободить ключ, если обработчик упал."""
    try:
        response = await call_next(request)
    except Exception:
        await _finish(request, None)
        raise
    claim: IdempotencyClaim | None = getattr(request.state, STATE_FIELD, None)
    if claim is None:
        return response
    body = await _read_body(response)
    await _finish(request, StoredResponse(response.status_code, _json_or_none(body)))
    return Response(content=body, status_code=response.status_code, headers=dict(response.headers))


async def _finish(request: Request, response: StoredResponse | None) -> None:
    claim: IdempotencyClaim | None = getattr(request.state, STATE_FIELD, None)
    if claim is None:
        return
    finish: FinishIdempotentRequest = request.app.state.services.finish_idempotent
    await finish.execute(claim.owner, claim.key, response)


async def _read_body(response: Response) -> bytes:
    # Ответ из call_next — поток; собираем его, чтобы и сохранить, и отдать клиенту.
    chunks = [chunk async for chunk in response.body_iterator]  # type: ignore[attr-defined]
    return b"".join(chunk if isinstance(chunk, bytes) else chunk.encode() for chunk in chunks)


def _json_or_none(body: bytes) -> object | None:
    if not body:
        return None
    try:
        parsed: object = json.loads(body)
    except ValueError:
        return None
    return parsed
