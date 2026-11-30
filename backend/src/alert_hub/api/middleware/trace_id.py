"""Middleware сквозного trace_id: берём из X-Trace-Id или генерируем, возвращаем в ответе (AGENTS 9.5)."""

import re
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from structlog.contextvars import bind_contextvars, clear_contextvars

from alert_hub.adapters.observability.trace import TRACE_ID_HEADER, bind_trace_id, new_trace_id

_SAFE_TRACE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
"""Чужой trace_id принимаем, только если он безопасен для логов (без переводов строк и мусора)."""


async def trace_id_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Привязывает trace_id ко всем логам запроса."""
    incoming = request.headers.get(TRACE_ID_HEADER, "")
    trace_id = incoming if _SAFE_TRACE_ID.match(incoming) else new_trace_id()
    clear_contextvars()
    bind_trace_id(trace_id)
    bind_contextvars(trace_id=trace_id)
    response = await call_next(request)
    response.headers[TRACE_ID_HEADER] = trace_id
    return response
