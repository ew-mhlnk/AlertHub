"""Что нужно GET /metrics: сбор метрик и необязательный токен доступа (NFR-8; AGENTS 4, п. 32)."""

from dataclasses import dataclass

from alert_hub.application.use_cases.collect_metrics import CollectMetrics


@dataclass(frozen=True, slots=True)
class MetricsService:
    """token = None — эндпоинт открыт, доступ ограничивается сетью."""

    collect: CollectMetrics
    token: str | None = None
