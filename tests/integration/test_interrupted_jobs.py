"""Возврат задач после сбоя БД (NFR-4): только своих и только тех, чей итог не записан."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import asyncpg

from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from helpers.database import MigratedDatabase

WORKER = "worker-interrupted"


async def _job(owner: asyncpg.Connection, status: str, worker: str | None) -> UUID:
    return await owner.fetchval(  # type: ignore[no-any-return]
        "INSERT INTO scheduled_jobs (kind, run_at, arguments, status, locked_by, locked_until) "
        "VALUES ('gap_recovery', now(), '{}', $1, $2, now() + interval '10 minutes') RETURNING id",
        status, worker,
    )  # fmt: skip


async def test_only_own_unfinished_job_is_requeued(test_database: MigratedDatabase, owner: asyncpg.Connection) -> None:
    jobs = [
        await _job(owner, "running", WORKER),
        await _job(owner, "running", "other-worker"),  # аренда истекла, и задачу взял другой воркер
        await _job(owner, "done", None),  # итог записан, потерялся только ответ БД
    ]
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    try:
        async with SqlIngestionUnitOfWork(engine, WORKER, timedelta(minutes=10)) as unit_of_work:
            for job_id in jobs:
                await unit_of_work.jobs.requeue_interrupted(job_id, datetime.now(UTC) + timedelta(days=1), "сбой БД")
            await unit_of_work.commit()
        statuses = [await owner.fetchval("SELECT status FROM scheduled_jobs WHERE id = $1", job_id) for job_id in jobs]
        assert statuses == ["pending", "running", "done"]
    finally:
        await owner.execute("DELETE FROM scheduled_jobs WHERE id = ANY($1::uuid[])", jobs)
        await engine.dispose()
