"""PostgreSQL: параметры приёма данных из справочника parameters (FR-11; AGENTS 3, п. 6)."""

import json
import time
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.parameters import IngestionParameters, MissingParameterError

_KEYS: tuple[str, ...] = (
    "clock_future_tolerance_sec",
    "pft_history_limit_sec",
    "seq_reset_tolerance_sec",
    "reconcile_units_state_interval_sec",
    "reconcile_units_registry_interval_sec",
    "reconcile_in_flight_grace_sec",
)
_LOAD = text("SELECT key, value FROM parameters WHERE key = ANY(:keys)")


class SqlIngestionParameters:
    """Реализация IngestionParametersSource с коротким кэшем в памяти.

    Кэш на cache_ttl_sec секунд, чтобы не читать справочник на каждое сообщение. Правка справочника
    подхватывается не позже чем через cache_ttl_sec — без перезапуска и деплоя (FR-11).
    """

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: IngestionParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> IngestionParameters:
        """Текущие параметры; нет ключа в справочнике — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_LOAD, {"keys": list(_KEYS)})).all()
        values = {row.key: _seconds(row.key, row.value) for row in rows}
        self._cached = IngestionParameters(
            clock_future_tolerance=_required(values, "clock_future_tolerance_sec"),
            pft_history_limit=_required(values, "pft_history_limit_sec"),
            seq_reset_tolerance=_required(values, "seq_reset_tolerance_sec"),
            units_state_interval=_required(values, "reconcile_units_state_interval_sec"),
            units_registry_interval=_required(values, "reconcile_units_registry_interval_sec"),
            reconcile_in_flight_grace=_required(values, "reconcile_in_flight_grace_sec"),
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
