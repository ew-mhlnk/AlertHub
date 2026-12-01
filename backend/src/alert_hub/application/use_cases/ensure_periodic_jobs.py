"""Постановка периодических задач приёма данных при старте воркера (ТЗ 5.4; AGENTS 4, п. 27)."""

from datetime import timedelta

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.use_cases.bind_waiting_trips import next_waiting_trips_job
from alert_hub.application.use_cases.check_liveness import next_liveness_job
from alert_hub.application.use_cases.flush_last_seen import next_last_seen_flush_job
from alert_hub.application.use_cases.reconcile_units_state import next_units_state_job
from alert_hub.application.use_cases.run_retention import next_retention_job
from alert_hub.application.use_cases.sync_units_registry import next_units_registry_job

logger = structlog.get_logger(__name__)

FIRST_WAITING_TRIPS_CHECK = timedelta(minutes=5)
"""Первая проверка рейсов без трекера — после первой синхронизации реестра, чтобы не поднять TECH-TRIP-UNIT
по рейсу, трекер которого просто ещё не успели загрузить из PFT после старта."""


class EnsurePeriodicJobs:
    """Ставит сверку seq, синхронизацию реестра, сброс LastSeen, проверку молчания и сроки хранения, если их ещё нет.

    Каждая задача одна на кластер благодаря dedup_key, поэтому старт второй реплики ничего не дублирует.
    Первая синхронизация реестра идёт сразу: новые трекеры попадают в units, не дожидаясь часа.
    Проверка рейсов без трекера — чуть позже (FIRST_WAITING_TRIPS_CHECK).
    """

    def __init__(self, unit_of_work: IngestionUnitOfWorkFactory, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self) -> int:
        """Возвращает, сколько задач было поставлено (0 — все уже были)."""
        now = self._clock.now()
        created = 0
        async with self._unit_of_work() as unit_of_work:
            jobs = (
                next_units_registry_job(now),
                next_units_state_job(now),
                next_last_seen_flush_job(now),
                next_waiting_trips_job(now + FIRST_WAITING_TRIPS_CHECK),
                next_liveness_job(now),
                next_retention_job(now),
            )
            for job in jobs:
                if await unit_of_work.jobs.schedule(job):
                    created += 1
            await unit_of_work.commit()
        logger.info("periodic_jobs_ensured", created=created)
        return created
