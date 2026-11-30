"""Сквозной trace_id через contextvars (AGENTS 9.5): попадает во все логи и исходящие заголовки X-Trace-Id."""

from contextvars import ContextVar
from uuid import uuid4

TRACE_ID_HEADER = "X-Trace-Id"

_current_trace_id: ContextVar[str | None] = ContextVar("trace_id", default=None)


def new_trace_id() -> str:
    """Генерирует новый trace_id."""
    return uuid4().hex


def bind_trace_id(trace_id: str) -> None:
    """Делает trace_id текущим для этого запроса или сообщения."""
    _current_trace_id.set(trace_id)


def current_trace_id() -> str | None:
    """Текущий trace_id или None вне запроса."""
    return _current_trace_id.get()
