"""PostgreSQL: параметры уведомлений из справочника parameters (FR-11, FR-34, FR-51; AGENTS 4, п. 26; NFR-6)."""

import json
import time
from collections.abc import Mapping
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.notifications import NotificationParameters
from alert_hub.application.ports.parameters import MissingParameterError
from alert_hub.domain.notifications.delivery import RetrySchedule
from alert_hub.domain.notifications.digest import DigestPolicy

RETRY_KEY = "notification_retry_delays_sec"
LINK_TTL_KEY = "reaction_link_ttl_sec"
ZONE_KEY = "notification_timezone"
DIGEST_WINDOW_KEY = "digest_window_sec"
DIGEST_THRESHOLD_KEY = "digest_threshold"
_KEYS = [RETRY_KEY, LINK_TTL_KEY, ZONE_KEY, DIGEST_WINDOW_KEY, DIGEST_THRESHOLD_KEY]
_LOAD = text("SELECT key, value::text AS value FROM parameters WHERE key = ANY(:keys)")
"""value — jsonb; читаем текстом и разбираем сами: драйвер отдаёт строку JSON и для "Europe/Minsk", и для 600."""


class SqlNotificationParameters:
    """Реализация NotificationParametersSource с коротким кэшем: правка справочника подхватывается без деплоя."""

    def __init__(self, engine: AsyncEngine, cache_ttl_sec: float) -> None:
        self._engine = engine
        self._cache_ttl_sec = cache_ttl_sec
        self._cached: NotificationParameters | None = None
        self._loaded_at = 0.0

    async def load(self) -> NotificationParameters:
        """Текущие параметры; нет ключа или неверный формат — MissingParameterError."""
        if self._cached is not None and time.monotonic() - self._loaded_at < self._cache_ttl_sec:
            return self._cached
        async with self._engine.connect() as connection:
            rows = (await connection.execute(_LOAD, {"keys": _KEYS})).all()
        values = {row.key: json.loads(row.value) for row in rows}
        self._cached = NotificationParameters(
            retry=RetrySchedule(tuple(timedelta(seconds=delay) for delay in _delays(values))),
            link_ttl=timedelta(seconds=_number(values, LINK_TTL_KEY, minimum=1)),
            zone=_zone(values),
            digest=DigestPolicy(
                window=timedelta(seconds=_number(values, DIGEST_WINDOW_KEY, minimum=1)),
                threshold=int(_number(values, DIGEST_THRESHOLD_KEY, minimum=0)),
            ),
        )
        self._loaded_at = time.monotonic()
        return self._cached


def _number(values: Mapping[str, object], key: str, minimum: float) -> float:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float) or value < minimum:
        raise MissingParameterError(f"Параметр {key} должен быть числом не меньше {minimum}")
    return float(value)


def _delays(values: Mapping[str, object]) -> list[float]:
    raw = values.get(RETRY_KEY)
    if not isinstance(raw, list) or not all(isinstance(item, int | float) and item > 0 for item in raw):
        raise MissingParameterError(f"Параметр {RETRY_KEY} должен быть списком положительных пауз в секундах")
    return [float(item) for item in raw]


def _zone(values: Mapping[str, object]) -> ZoneInfo:
    name = values.get(ZONE_KEY)
    if not isinstance(name, str):
        raise MissingParameterError(f"Параметр {ZONE_KEY} должен быть именем часового пояса IANA")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise MissingParameterError(f"Неизвестный часовой пояс {name}") from error
