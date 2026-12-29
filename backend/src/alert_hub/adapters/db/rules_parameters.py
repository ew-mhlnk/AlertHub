"""PostgreSQL: параметры правил из справочника parameters (FR-11; ТЗ 4.1.1 — коды REGIMHOU через справочник)."""

import json
import time
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.parameters import MissingParameterError
from alert_hub.application.ports.rules_store import RulesParameters
from alert_hub.domain.models.enums import ReeferMode

LOOKBACK_KEY = "rules_lookback_sec"
RERUN_LOOKBACK_KEY = "rules_rerun_lookback_sec"
MODE_CODES_KEY = "reefer_mode_codes"
HYGIENE_FROM_KEY = "order_hygiene_from"
_KEYS = [LOOKBACK_KEY, MODE_CODES_KEY, RERUN_LOOKBACK_KEY, HYGIENE_FROM_KEY]
_LOAD = text("SELECT key, value FROM parameters WHERE key = ANY(:keys)")


class SqlRulesParameters:
    """Реализация RulesParametersSource с коротким кэшем, как у параметров приёма (правка без деплоя)."""

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: RulesParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> RulesParameters:
        """Текущие параметры; нет ключа или неверный формат — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_LOAD, {"keys": _KEYS})).all()
        values = {row.key: json.loads(row.value) if isinstance(row.value, str) else row.value for row in rows}
        self._cached = RulesParameters(
            lookback=_seconds(values, LOOKBACK_KEY),
            reefer_mode_codes=_mode_codes(values),
            rerun_lookback=_seconds(values, RERUN_LOOKBACK_KEY),
            order_hygiene_from=_hygiene_from(values),
        )
        self._loaded_at = time.monotonic()
        return self._cached


def _seconds(values: Mapping[str, object], key: str) -> timedelta:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        raise MissingParameterError(f"Параметр {key} должен быть положительным числом секунд")
    return timedelta(seconds=value)


def _mode_codes(values: Mapping[str, object]) -> Mapping[int, ReeferMode]:
    raw = values.get(MODE_CODES_KEY)
    if not isinstance(raw, dict):
        raise MissingParameterError(f"Параметр {MODE_CODES_KEY} должен быть объектом «код → режим»")
    try:
        return {int(code): ReeferMode(mode) for code, mode in raw.items()}
    except ValueError as error:
        raise MissingParameterError(f"Неверное значение {MODE_CODES_KEY}: {error}") from error


def _hygiene_from(values: Mapping[str, object]) -> Mapping[str, datetime]:
    raw = values.get(HYGIENE_FROM_KEY, {})
    if not isinstance(raw, dict):
        raise MissingParameterError(f"Параметр {HYGIENE_FROM_KEY} должен быть объектом «проверка → дата»")
    try:
        # Дата без времени — начало суток UTC: для «проверять заказы с такого-то числа» этой точности достаточно.
        dates = {code: datetime.fromisoformat(since) for code, since in raw.items()}
    except (TypeError, ValueError) as error:
        raise MissingParameterError(f"Неверное значение {HYGIENE_FROM_KEY}: {error}") from error
    return {code: since if since.tzinfo else since.replace(tzinfo=UTC) for code, since in dates.items()}
