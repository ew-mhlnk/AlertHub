"""Сценарий «готов ли сервис»: опрос зависимостей для /health/ready (AGENTS 4, п. 29; 9.5)."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass

import structlog

from alert_hub.application.ports.health import HealthProbe

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class ComponentHealth:
    """Состояние одной зависимости."""

    name: str
    healthy: bool


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    """Итог проверки: сервис готов, только если готовы все зависимости."""

    components: tuple[ComponentHealth, ...]

    @property
    def ready(self) -> bool:
        """True, если все зависимости доступны."""
        return all(component.healthy for component in self.components)


class CheckReadiness:
    """Опрашивает зависимости параллельно, каждую — с таймаутом.

    Таймаут обязателен: зависший брокер не должен вешать проверку оркестратора (AGENTS 9.3).
    """

    def __init__(self, probes: Sequence[HealthProbe], timeout_sec: float) -> None:
        self._probes = tuple(probes)
        self._timeout_sec = timeout_sec

    async def execute(self) -> ReadinessReport:
        """Возвращает состояние всех зависимостей."""
        results = await asyncio.gather(*(self._check_one(probe) for probe in self._probes))
        return ReadinessReport(components=tuple(results))

    async def _check_one(self, probe: HealthProbe) -> ComponentHealth:
        try:
            await asyncio.wait_for(probe.check(), timeout=self._timeout_sec)
        except Exception as error:  # любая ошибка зависимости значит «не готова»
            # Детали пишем только в лог: наружу /health не раскрывает хосты и тексты ошибок.
            logger.warning("dependency_unhealthy", dependency=probe.name, error_type=type(error).__name__)
            return ComponentHealth(name=probe.name, healthy=False)
        return ComponentHealth(name=probe.name, healthy=True)
