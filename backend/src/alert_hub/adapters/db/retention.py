"""PostgreSQL: сроки хранения — месячные партиции журналов и ключи идемпотентности (AGENTS 4, пп. 23, 25, 31).

Партиции создаёт alerthub_ensure_month_partition, а удаляет alerthub_drop_expired_partitions: у роли приложения
нет прав DDL на журналы, обе функции SECURITY DEFINER. Партиция удаляется, только если весь её месяц старше срока.
Ключи идемпотентности — обычная таблица: строки удаляются, когда и срок прошёл, и сам ключ истёк.
Завершённые задачи scheduled_jobs удаляются пачками; ждущие и выполняемые не трогаются, сколько бы им ни было лет.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.retention import RetentionPolicy

PARTITIONED_JOURNALS = (
    "alert_timeline", "alert_evidence", "deliveries", "audit_log", "directory_revisions", "processed_messages",
)  # fmt: skip
"""Журналы с месячными партициями; тот же список — в функции alerthub_drop_expired_partitions (миграция 0022)."""

_POLICIES = text("SELECT data_kind, retention_days FROM retention_policies ORDER BY data_kind")
_ENSURE = text(
    "SELECT alerthub_ensure_month_partition(:table, month_start::date) FROM generate_series("
    "date_trunc('month', CAST(:now AS timestamptz) AT TIME ZONE 'UTC'), "
    "date_trunc('month', CAST(:now AS timestamptz) AT TIME ZONE 'UTC') + make_interval(months => :ahead), "
    "interval '1 month') AS month_start"
)
_DROP = text("SELECT alerthub_drop_expired_partitions(:table, CAST(:cutoff AS date))")
_DELETE_IDEMPOTENCY = text("DELETE FROM idempotency_keys WHERE created_at < :cutoff AND expires_at < now()")

# Список статусов — как в индексе ix_scheduled_jobs_finished (миграция 0026): без совпадения индекс не сработает.
_DELETE_JOBS = text(
    "DELETE FROM scheduled_jobs WHERE id IN (SELECT id FROM scheduled_jobs "
    "WHERE status IN ('done', 'failed', 'cancelled') AND updated_at < :cutoff LIMIT :batch)"
)
JOBS_BATCH = 10_000
"""Сколько задач удалять за одну транзакцию: первая очистка старой таблицы не должна держать её долго."""


class SqlRetention:
    """Реализация RetentionStore."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def policies(self) -> Sequence[RetentionPolicy]:
        """Сроки из справочника retention_policies."""
        async with self._engine.connect() as connection:
            rows = await connection.execute(_POLICIES)
            return [RetentionPolicy(row.data_kind, timedelta(days=row.retention_days)) for row in rows]

    async def prepare_partitions(self, now: datetime, months_ahead: int) -> None:
        """Партиции всех журналов с текущего месяца на months_ahead вперёд."""
        async with self._engine.begin() as connection:
            for table in PARTITIONED_JOURNALS:
                await connection.execute(_ENSURE, {"table": table, "now": now, "ahead": months_ahead})

    async def purge(self, policy: RetentionPolicy, cutoff: datetime) -> int | None:
        """Число удалённых партиций (журналы) или строк (idempotency_keys, scheduled_jobs)."""
        if policy.data_kind == "scheduled_jobs":
            return await self._purge_jobs(cutoff)
        async with self._engine.begin() as connection:
            if policy.data_kind in PARTITIONED_JOURNALS:
                dropped = await connection.execute(_DROP, {"table": policy.data_kind, "cutoff": cutoff.date()})
                return int(dropped.scalar_one())
            if policy.data_kind == "idempotency_keys":
                return (await connection.execute(_DELETE_IDEMPOTENCY, {"cutoff": cutoff})).rowcount
        return None

    async def _purge_jobs(self, cutoff: datetime) -> int:
        total = 0
        while True:
            async with self._engine.begin() as connection:
                removed = (await connection.execute(_DELETE_JOBS, {"cutoff": cutoff, "batch": JOBS_BATCH})).rowcount
            total += removed
            if removed < JOBS_BATCH:
                return total
