"""PostgreSQL: параметры проверки документов из справочника parameters (FR-6, FR-11; ТЗ 5.8).

Значения по умолчанию заводит миграция 0016; они правятся через справочник без деплоя.
"""

import json
import time
from collections.abc import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.documents_store import DocumentsParameters
from alert_hub.application.ports.parameters import MissingParameterError
from alert_hub.domain.directories.unchecked_documents import (
    UNCHECKED_TYPES_KEY,
    UncheckedDocumentsError,
    parse_unchecked_documents,
)
from alert_hub.domain.models.document import DocumentType
from alert_hub.domain.rules.document_check import WarnDaysPolicy

ZONE_KEY = "documents_timezone"
DEFAULT_DAYS_KEY = "documents_warn_days_default"
BY_TYPE_KEY = "documents_warn_days_by_type"
DAILY_HOUR_KEY = "documents_daily_check_hour"
_KEYS = [ZONE_KEY, DEFAULT_DAYS_KEY, BY_TYPE_KEY, DAILY_HOUR_KEY, UNCHECKED_TYPES_KEY]
_LOAD = text("SELECT key, value::text AS value FROM parameters WHERE key = ANY(:keys)")
"""value — jsonb; читаем текстом и разбираем сами: иначе строку "Europe/Minsk" не отличить от JSON-текста."""
HOURS_IN_DAY = 24
MAX_WARN_DAYS = 3650
"""Предупреждать раньше чем за 10 лет бессмысленно: такое значение — опечатка в справочнике."""


class SqlDocumentsParameters:
    """Реализация DocumentsParametersSource с коротким кэшем."""

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: DocumentsParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> DocumentsParameters:
        """Текущие параметры; нет ключа или неверный формат — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_LOAD, {"keys": _KEYS})).all()
        values = {row.key: json.loads(row.value) for row in rows}
        self._cached = DocumentsParameters(
            zone=_zone(values),
            warn=WarnDaysPolicy(_whole_number(values, DEFAULT_DAYS_KEY, MAX_WARN_DAYS), _by_type(values)),
            daily_check_hour=_whole_number(values, DAILY_HOUR_KEY, HOURS_IN_DAY - 1),
            unchecked=_unchecked(values),
        )
        self._loaded_at = time.monotonic()
        return self._cached


def _whole_number(values: Mapping[str, object], key: str, maximum: int) -> int:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
        raise MissingParameterError(f"Параметр {key} должен быть целым числом от 0 до {maximum}")
    return value


def _by_type(values: Mapping[str, object]) -> dict[str, int]:
    raw = values.get(BY_TYPE_KEY)
    if not isinstance(raw, dict):
        raise MissingParameterError(f"Параметр {BY_TYPE_KEY} должен быть объектом «тип документа → дни»")
    days: dict[str, int] = {}
    for document_type, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise MissingParameterError(f"В {BY_TYPE_KEY} у {document_type} должно быть целое число дней")
        days[str(document_type)] = value
    return days


def _unchecked(values: Mapping[str, object]) -> frozenset[DocumentType]:
    try:
        return parse_unchecked_documents(values.get(UNCHECKED_TYPES_KEY))
    except UncheckedDocumentsError as error:
        raise MissingParameterError(f"Параметр {UNCHECKED_TYPES_KEY}: {error}") from error


def _zone(values: Mapping[str, object]) -> ZoneInfo:
    name = values.get(ZONE_KEY)
    if not isinstance(name, str):
        raise MissingParameterError(f"Параметр {ZONE_KEY} должен быть именем часового пояса IANA")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise MissingParameterError(f"Неизвестный часовой пояс {name}") from error
