"""Ограничение частоты запросов на автора (ТЗ 7.2; AGENTS 4, п. 25).

Лимит — в справочнике parameters (api_rate_limit_per_minute), окно — минута. Счётчик живёт в Redis.
Если Redis недоступен, запрос пропускается: Redis — только кэш, его потеря не должна останавливать API
(п. 25). Сбой пишется в лог (метрика — этап 7.4).
"""

import structlog

from alert_hub.application.ports.rate_limit import ApiParametersSource, CounterUnavailableError, RequestCounter

WINDOW_SEC = 60
_log = structlog.get_logger(__name__)


class RateLimitedError(Exception):
    """Лимит исчерпан: ответ 429 с заголовком Retry-After."""

    def __init__(self, retry_after_sec: int) -> None:
        super().__init__(f"Превышен лимит запросов, повторите через {retry_after_sec} с")
        self.retry_after_sec = retry_after_sec


class EnforceRateLimit:
    """Учитывает запрос автора и отклоняет его, если лимит окна исчерпан."""

    def __init__(self, counter: RequestCounter, parameters: ApiParametersSource) -> None:
        self._counter = counter
        self._parameters = parameters

    async def execute(self, caller_key: str) -> None:
        """caller_key — Caller.key. Ошибка — RateLimitedError (429)."""
        limit = (await self._parameters.load()).rate_limit_per_minute
        try:
            window = await self._counter.increment(caller_key, WINDOW_SEC)
        except CounterUnavailableError:
            _log.warning("rate_limit_skipped", reason="counter_unavailable")
            return
        if window.count > limit:
            raise RateLimitedError(max(window.resets_in_sec, 1))
