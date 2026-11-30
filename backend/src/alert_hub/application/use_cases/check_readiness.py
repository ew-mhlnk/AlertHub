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
    informational: frozenset[str] = frozenset()

    @property
    def ready(self) -> bool:
        """True, если доступны все зависимости, кроме информационных (статус pft_heartbeat, AGENTS 4, п. 29)."""
        return all(component.healthy for component in self.components if component.name not in self.informational)


@dataclass(frozen=True, slots=True)
class InformationalProbe:
    """Обёртка проверки: статус показывается в /health/ready, но готовность сервиса от него не зависит."""

    probe: HealthProbe

    @property
    def name(self) -> str:
        """Имя исходной проверки."""
        return self.probe.name

    async def check(self) -> None:
        """Выполняет исходную проверку."""
        await self.probe.check()


class CheckReadiness:
    """Опрашивает зависимости параллельно, каждую — с таймаутом.

    Проверки, обёрнутые в InformationalProbe, попадают в ответ, но не делают сервис «неготовым»: например,
    связь с PFT (её потеря — FR-7, а не причина снимать API с балансировщика).

    Таймаут обязателен: зависший брокер не должен вешать проверку оркестратора (AGENTS 9.3).
    """

    def __init__(self, probes: Sequence[HealthProbe], timeout_sec: float) -> None:
        self._probes = tuple(probes)
        self._timeout_sec = timeout_sec
        self._informational = frozenset(probe.name for probe in probes if isinstance(probe, InformationalProbe))

    async def execute(self) -> ReadinessReport:
        """Возвращает состояние всех зависимостей."""
        results = await asyncio.gather(*(self._check_one(probe) for probe in self._probes))
        return ReadinessReport(components=tuple(results), informational=self._informational)

    async def _check_one(self, probe: HealthProbe) -> ComponentHealth:
        try:
            await asyncio.wait_for(probe.check(), timeout=self._timeout_sec)
        except Exception as error:  # любая ошибка зависимости значит «не готова»
            # Детали пишем только в лог: наружу /health не раскрывает хосты и тексты ошибок.
            logger.warning("dependency_unhealthy", dependency=probe.name, error_type=type(error).__name__)
            return ComponentHealth(name=probe.name, healthy=False)
        return ComponentHealth(name=probe.name, healthy=True)
