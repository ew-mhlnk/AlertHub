"""PostgreSQL: параметры контроля молчания из справочника parameters (FR-11; AGENTS 3, п. 6)."""

import json
import time
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.liveness import LivenessParameters
from alert_hub.application.ports.parameters import MissingParameterError

_KEYS = ("pft_heartbeat_timeout_sec", "liveness_check_interval_sec", "liveness_grace_sec")
_LOAD = text("SELECT key, value FROM parameters WHERE key = ANY(:keys)")


class SqlLivenessParameters:
    """Реализация LivenessParametersSource с коротким кэшем: правка справочника подхватывается без деплоя."""

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: LivenessParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> LivenessParameters:
        """Текущие параметры; нет ключа — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_LOAD, {"keys": list(_KEYS)})).all()
        values = {row.key: _seconds(row.key, row.value) for row in rows}
        self._cached = LivenessParameters(
            heartbeat_timeout=_required(values, "pft_heartbeat_timeout_sec"),
            check_interval=_required(values, "liveness_check_interval_sec"),
            grace=_required(values, "liveness_grace_sec"),
        )
        self._loaded_at = time.monotonic()
        return self._cached


def _seconds(key: str, raw_value: object) -> float:
    value = json.loads(raw_value) if isinstance(raw_value, str) else raw_value
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
        raise MissingParameterError(f"Параметр {key} должен быть неотрицательным числом секунд")
    return float(value)


def _required(values: dict[str, float], key: str) -> timedelta:
    if key not in values:
        raise MissingParameterError(f"В справочнике parameters нет ключа {key}")
    return timedelta(seconds=values[key])
