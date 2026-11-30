"""Настройка structlog: JSON-логи с trace_id и маскированием секретов и контактов (NFR-7; AGENTS 9.4)."""

import logging
from collections.abc import MutableMapping
from typing import Any

import structlog

from alert_hub.adapters.observability.trace import current_trace_id

MASK = "***"
SENSITIVE_KEYS: frozenset[str] = frozenset(
    {"authorization", "api_key", "token", "secret", "password", "phone", "email", "x-api-key"}
)
"""Поля, значения которых никогда не попадают в лог как есть."""


def mask_sensitive_fields(
    _logger: object, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Заменяет значения чувствительных полей на ***. Совпадение — по имени поля без учёта регистра."""
    for key in list(event_dict):
        if _is_sensitive(key):
            event_dict[key] = MASK
    return event_dict


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in SENSITIVE_KEYS)


def add_trace_id(_logger: object, _method_name: str, event_dict: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Добавляет trace_id текущего запроса или сообщения."""
    trace_id = current_trace_id()
    if trace_id is not None:
        event_dict.setdefault("trace_id", trace_id)
    return event_dict


def configure_logging(level: str) -> None:
    """Включает JSON-логи. Время — UTC (NFR-6)."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_trace_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            mask_sensitive_fields,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level.upper()]),
        cache_logger_on_first_use=True,
    )
