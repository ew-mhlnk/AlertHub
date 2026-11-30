"""PostgreSQL: параметры API из справочника parameters (ТЗ 7.2; FR-11). Значения по умолчанию — миграция 0018."""

import json
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.parameters import MissingParameterError
from alert_hub.application.ports.rate_limit import ApiParameters

RATE_LIMIT_KEY = "api_rate_limit_per_minute"
_LOAD = text("SELECT value::text AS value FROM parameters WHERE key = :key")


class SqlApiParameters:
    """Реализация ApiParametersSource с коротким кэшем: справочник не читается на каждый запрос."""

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: ApiParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> ApiParameters:
        """Текущие параметры; нет ключа или он не целое положительное число — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            raw_value = (await connection.execute(_LOAD, {"key": RATE_LIMIT_KEY})).scalar_one_or_none()
        value = None if raw_value is None else json.loads(raw_value)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise MissingParameterError(f"Параметр {RATE_LIMIT_KEY} должен быть целым числом больше 0")
        self._cached = ApiParameters(rate_limit_per_minute=value)
        self._loaded_at = time.monotonic()
        return self._cached
