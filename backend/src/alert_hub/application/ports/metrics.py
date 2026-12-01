"""Порт метрик для Prometheus (NFR-8; AGENTS 4, п. 32).

Метрики считаются в момент запроса /metrics из БД, брокера и Redis: так любая реплика API отдаёт одинаковые
значения, а после перезапуска ничего не обнуляется.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class MetricSample:
    """Одно значение метрики с метками. Имена и описания — в каталоге метрик адаптера Prometheus."""

    name: str
    value: float
    labels: tuple[tuple[str, str], ...] = field(default_factory=tuple)


class MetricsSource(Protocol):
    """Источник метрик: БД, брокер или Redis."""

    @property
    def source_name(self) -> str:
        """Имя для метрики alerthub_metrics_source_up{source=...}."""
        ...

    async def collect(self) -> Sequence[MetricSample]:
        """Текущие значения. Ошибка — исключение: источник отмечается недоступным."""
        ...
