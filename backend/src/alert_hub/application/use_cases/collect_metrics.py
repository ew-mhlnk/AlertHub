"""Сбор метрик для GET /metrics (NFR-8; AGENTS 4, п. 32).

Источники опрашиваются параллельно, каждый — с ограничением по времени. Сбой или зависание одного источника
не ломает ответ: его значения пропадают, а alerthub_metrics_source_up{source} становится 0 — на это тоже есть
правило оповещения.
"""

import asyncio
from collections.abc import Sequence

import structlog

from alert_hub.application.ports.metrics import MetricSample, MetricsSource

logger = structlog.get_logger(__name__)

SOURCE_UP = "alerthub_metrics_source_up"


class CollectMetrics:
    """Все метрики сервиса одним списком."""

    def __init__(self, sources: Sequence[MetricsSource], timeout_sec: float) -> None:
        self._sources = sources
        self._timeout_sec = timeout_sec

    async def execute(self) -> list[MetricSample]:
        """Значения всех доступных источников и признак доступности каждого."""
        results = await asyncio.gather(*(self._collect(source) for source in self._sources))
        samples: list[MetricSample] = []
        for source, collected in zip(self._sources, results, strict=True):
            samples.append(
                MetricSample(SOURCE_UP, 0.0 if collected is None else 1.0, (("source", source.source_name),))
            )
            samples.extend(collected or ())
        return samples

    async def _collect(self, source: MetricsSource) -> Sequence[MetricSample] | None:
        try:
            return await asyncio.wait_for(source.collect(), timeout=self._timeout_sec)
        except Exception:
            logger.exception("metrics_source_failed", source=source.source_name)
            return None
