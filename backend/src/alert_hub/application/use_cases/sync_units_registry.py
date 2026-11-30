"""Reconciler, раз в час: синхронизация реестра трекеров с GET /units (ТЗ 5.4)."""

from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParametersSource
from alert_hub.application.ports.pft import PftClient
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.bind_waiting_trips import BindWaitingTrips

logger = structlog.get_logger(__name__)

UNITS_REGISTRY_SCOPE = "units_registry"


@dataclass(frozen=True, slots=True)
class SyncUnitsRegistryDependencies:
    """Порты синхронизации реестра."""

    unit_of_work: IngestionUnitOfWorkFactory
    pft: PftClient
    parameters: IngestionParametersSource
    clock: Clock
    waiting_trips: BindWaitingTrips


class SyncUnitsRegistry:
    """Добавляет новые трекеры PFT в таблицу units — с этого момента они под контролем молчания (этап 5).

    Трекеры, которых больше нет в PFT, не удаляются: по ним остаются алерты и журнал.
    """

    periodic = True

    def __init__(self, dependencies: SyncUnitsRegistryDependencies) -> None:
        self._deps = dependencies

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Синхронизирует реестр и возвращает следующий запуск через units_registry_interval."""
        units = await self._deps.pft.list_units()
        added = 0
        async with self._deps.unit_of_work() as unit_of_work:
            for unit in units:
                if await unit_of_work.units.register(unit.unit_id, unit.plate):
                    added += 1
            await unit_of_work.commit()
        logger.info("units_registry_synced", total=len(units), added=added)
        # Рейсы, пришедшие раньше своих трекеров (первая синхронизация после старта, новый прицеп),
        # привязываются сразу, а не со следующей проверкой по расписанию.
        await self._deps.waiting_trips.execute(raise_missing=False)
        parameters = await self._deps.parameters.load()
        return next_units_registry_job(self._deps.clock.now() + parameters.units_registry_interval)


def next_units_registry_job(run_at: datetime) -> NewJob:
    """Следующий запуск синхронизации реестра. dedup_key — одна задача на кластер (NFR-4)."""
    return NewJob(
        kind=JobKind.RECONCILE,
        run_at=run_at,
        arguments={"scope": UNITS_REGISTRY_SCOPE},
        dedup_key=f"reconcile:{UNITS_REGISTRY_SCOPE}",
    )
