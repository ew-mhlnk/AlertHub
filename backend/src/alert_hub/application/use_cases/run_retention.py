"""Плановая задача сроков хранения (scheduled_jobs.kind = retention): AGENTS 4, п. 23; D-5.

Раз в сутки: создаёт месячные партиции журналов на два месяца вперёд (иначе новые строки попадут в DEFAULT)
и удаляет данные старше срока из справочника retention_policies. Одна задача на кластер (dedup_key).
Сбой одного вида данных не мешает остальным: он попадёт в лог, а следующий запуск попробует снова.
"""

from datetime import datetime, timedelta

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.retention import RetentionPolicy, RetentionStore
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob

logger = structlog.get_logger(__name__)

RETENTION_JOB_KEY = "retention"
RETENTION_INTERVAL = timedelta(days=1)
"""Сроки считаются в днях, поэтому запуска раз в сутки достаточно."""
MONTHS_AHEAD = 2
"""Столько же месяцев вперёд создают миграции (migration_sql.create_monthly_partitions)."""


def next_retention_job(run_at: datetime) -> NewJob:
    """Следующий запуск. dedup_key — одна задача на кластер (NFR-4)."""
    return NewJob(kind=JobKind.RETENTION, run_at=run_at, dedup_key=RETENTION_JOB_KEY)


class RunRetention:
    """Готовит партиции и удаляет устаревшие данные по каждому сроку."""

    periodic = True

    def __init__(self, store: RetentionStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Выполняет обход и возвращает следующий запуск через сутки."""
        now = self._clock.now()
        await self._store.prepare_partitions(now, MONTHS_AHEAD)
        for policy in await self._store.policies():
            await self._purge(policy, now - policy.retention)
        return next_retention_job(self._clock.now() + RETENTION_INTERVAL)

    async def _purge(self, policy: RetentionPolicy, cutoff: datetime) -> None:
        try:
            removed = await self._store.purge(policy, cutoff)
        except Exception:
            logger.exception("retention_purge_failed", data_kind=policy.data_kind)
            return
        if removed is None:
            logger.warning("retention_kind_unsupported", data_kind=policy.data_kind)
            return
        logger.info("retention_purged", data_kind=policy.data_kind, cutoff=cutoff.isoformat(), removed=removed)
