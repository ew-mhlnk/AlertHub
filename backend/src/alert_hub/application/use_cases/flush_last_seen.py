"""Периодический сброс горячего кэша LastSeen из Redis в PostgreSQL (ТЗ 6.2; AGENTS 4, пп. 3, 25)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class FlushLastSeenDependencies:
    """Порты сброса и интервал между сбросами (технический параметр воркера)."""

    unit_of_work: IngestionUnitOfWorkFactory
    cache: LastSeenCache
    clock: Clock
    interval: timedelta


class FlushLastSeen:
    """Копирует LastSeen из Redis в PostgreSQL. После потери Redis данные восстанавливаются отсюда."""

    periodic = True

    def __init__(self, dependencies: FlushLastSeenDependencies) -> None:
        self._deps = dependencies

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Сбрасывает снимок кэша и возвращает следующий запуск."""
        records = await self._deps.cache.snapshot()
        async with self._deps.unit_of_work() as unit_of_work:
            await unit_of_work.last_seen.save_newer(records)
            await unit_of_work.commit()
        logger.info("last_seen_flushed", records=len(records))
        return next_last_seen_flush_job(self._deps.clock.now() + self._deps.interval)


def next_last_seen_flush_job(run_at: datetime) -> NewJob:
    """Следующий сброс LastSeen. dedup_key — одна задача на кластер (NFR-4)."""
    return NewJob(kind=JobKind.LAST_SEEN_FLUSH, run_at=run_at, dedup_key="last_seen_flush")
