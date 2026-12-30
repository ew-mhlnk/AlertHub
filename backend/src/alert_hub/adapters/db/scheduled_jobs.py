"""PostgreSQL: очередь отложенных задач scheduled_jobs (NFR-4, NFR-5; AGENTS 3, п. 5; 9.2)."""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob

_SCHEDULE = text(
    "INSERT INTO scheduled_jobs (kind, run_at, arguments, dedup_key) "
    "VALUES (:kind, :run_at, CAST(:arguments AS jsonb), :dedup_key) "
    "ON CONFLICT (dedup_key) WHERE dedup_key IS NOT NULL AND status IN ('pending', 'running') DO NOTHING "
    "RETURNING id"
)
# Просроченная аренда (locked_until в прошлом) значит, что воркер упал посреди задачи: её можно взять снова.
_CLAIM_DUE = text(
    "WITH due AS ("
    "  SELECT id FROM scheduled_jobs WHERE kind = ANY(:kinds) "
    "  AND (CAST(:partition AS jsonb) IS NULL OR arguments @> CAST(:partition AS jsonb)) AND ("
    "    (status = 'pending' AND run_at <= :now) OR (status = 'running' AND locked_until < :now))"
    "  ORDER BY run_at LIMIT :limit FOR UPDATE SKIP LOCKED) "
    "UPDATE scheduled_jobs AS job SET status = 'running', attempt = job.attempt + 1, locked_by = :worker, "
    "  locked_until = :locked_until, updated_at = now() "
    "FROM due WHERE job.id = due.id "
    "RETURNING job.id, job.kind, job.run_at, job.attempt, job.max_attempts, job.arguments"
)
_COMPLETE = text(
    "UPDATE scheduled_jobs SET status = 'done', locked_by = NULL, locked_until = NULL, updated_at = now() "
    "WHERE id = :job_id"
)
_RETRY_LATER = text(
    "UPDATE scheduled_jobs SET status = 'pending', run_at = :run_at, last_error = :error, locked_by = NULL, "
    "locked_until = NULL, updated_at = now() WHERE id = :job_id"
)
# Условие на аренду: ответ БД мог потеряться уже после записи итога, а задачу мог взять другой воркер.
_REQUEUE_INTERRUPTED = text(
    "UPDATE scheduled_jobs SET status = 'pending', run_at = :run_at, last_error = :error, locked_by = NULL, "
    "locked_until = NULL, updated_at = now() WHERE id = :job_id AND status = 'running' AND locked_by = :worker"
)
_FAIL = text(
    "UPDATE scheduled_jobs SET status = 'failed', last_error = :error, locked_by = NULL, locked_until = NULL, "
    "updated_at = now() WHERE id = :job_id"
)
_CANCEL = text(
    "UPDATE scheduled_jobs SET status = 'cancelled', updated_at = now() "
    "WHERE dedup_key = :dedup_key AND status = 'pending'"
)


class SqlScheduledJobs:
    """Реализация ScheduledJobQueue. worker_id и lease — кто и на сколько взял задачу."""

    def __init__(self, connection: AsyncConnection, worker_id: str, lease: timedelta) -> None:
        self._connection = connection
        self._worker_id = worker_id
        self._lease = lease

    async def schedule(self, job: NewJob) -> bool:
        """Ставит задачу; False — активная задача с тем же dedup_key уже есть."""
        result = await self._connection.execute(
            _SCHEDULE,
            {
                "kind": job.kind.value,
                "run_at": job.run_at,
                "arguments": json.dumps(dict(job.arguments)),
                "dedup_key": job.dedup_key,
            },
        )
        return result.first() is not None

    async def claim_due(
        self, kinds: Sequence[JobKind], limit: int, partition: Mapping[str, str] | None = None
    ) -> Sequence[ClaimedJob]:
        """Берёт задачи под аренду; занятые другой репликой пропускаются (SKIP LOCKED)."""
        # Время берём у БД: у всех реплик одни часы, и аренда не зависит от расхождения часов серверов.
        now: datetime = (await self._connection.execute(text("SELECT now()"))).scalar_one()
        result = await self._connection.execute(
            _CLAIM_DUE,
            {
                "kinds": [kind.value for kind in kinds],
                "partition": None if partition is None else json.dumps(dict(partition)),
                "now": now,
                "limit": limit,
                "worker": self._worker_id,
                "locked_until": now + self._lease,
            },
        )
        return [_claimed(row) for row in result]

    async def complete(self, job_id: UUID) -> None:
        """Задача выполнена."""
        await self._connection.execute(_COMPLETE, {"job_id": job_id})

    async def retry_later(self, job_id: UUID, run_at: datetime, error: str) -> None:
        """Вернуть задачу в очередь на run_at."""
        await self._connection.execute(_RETRY_LATER, {"job_id": job_id, "run_at": run_at, "error": error})

    async def requeue_interrupted(self, job_id: UUID, run_at: datetime, error: str) -> None:
        """Вернуть свою задачу, итог которой не записан."""
        arguments = {"job_id": job_id, "run_at": run_at, "error": error, "worker": self._worker_id}
        await self._connection.execute(_REQUEUE_INTERRUPTED, arguments)

    async def fail(self, job_id: UUID, error: str) -> None:
        """Попытки исчерпаны."""
        await self._connection.execute(_FAIL, {"job_id": job_id, "error": error})

    async def cancel(self, dedup_key: str) -> None:
        """Отменяет ещё не начатую задачу."""
        await self._connection.execute(_CANCEL, {"dedup_key": dedup_key})


def _claimed(row: Row[tuple[object, ...]]) -> ClaimedJob:
    arguments = row.arguments
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    if not isinstance(arguments, Mapping):
        raise TypeError("scheduled_jobs.arguments должен быть JSON-объектом")
    return ClaimedJob(
        id=row.id,
        kind=JobKind(row.kind),
        run_at=row.run_at,
        attempt=row.attempt,
        max_attempts=row.max_attempts,
        arguments={str(key): str(value) for key, value in arguments.items()},
    )
