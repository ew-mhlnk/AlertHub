"""Исполнитель scheduled_jobs (NFR-4, NFR-5; AGENTS 9.3): завершение, повтор с паузой, отказ после лимита."""

from datetime import timedelta

import pytest

from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.ensure_periodic_jobs import EnsurePeriodicJobs
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs, handler_key
from helpers.ingestion_fakes import NOW, FakeUnitOfWork, FixedClock, InMemoryIngestion


class ScriptedHandler:
    """Обработчик, который падает заданное число раз, потом возвращает follow_up."""

    def __init__(self, periodic: bool, failures: int, follow_up: NewJob | None = None) -> None:
        self.periodic = periodic
        self._failures = failures
        self._follow_up = follow_up
        self.calls = 0

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        self.calls += 1
        if self.calls <= self._failures:
            raise ConnectionError("PFT down")
        return self._follow_up


def _runner(store: InMemoryIngestion, handler: ScriptedHandler, key: str) -> RunDueJobs:
    return RunDueJobs(store.unit_of_work, {key: handler}, FixedClock())


async def _put(store: InMemoryIngestion, job: NewJob) -> None:
    await store.unit_of_work().jobs.schedule(job)


async def test_successful_job_is_completed_and_follow_up_scheduled_with_same_key() -> None:
    store = InMemoryIngestion()
    job = NewJob(JobKind.LAST_SEEN_FLUSH, NOW, dedup_key="last_seen_flush")
    follow_up = NewJob(JobKind.LAST_SEEN_FLUSH, NOW + timedelta(minutes=1), dedup_key="last_seen_flush")
    await _put(store, job)
    assert (
        await _runner(store, ScriptedHandler(True, 0, follow_up), handler_key(JobKind.LAST_SEEN_FLUSH)).execute(10) == 1
    )
    assert [stored.status for stored in store.jobs] == ["done", "pending"]
    assert store.jobs[1].job.run_at == follow_up.run_at


async def test_failed_job_is_retried_later_with_backoff() -> None:
    store = InMemoryIngestion()
    await _put(store, NewJob(JobKind.GAP_RECOVERY, NOW, {"unit_id": "U1"}))
    await _runner(store, ScriptedHandler(False, 1), handler_key(JobKind.GAP_RECOVERY)).execute(10)
    stored = store.jobs[0]
    assert stored.status == "pending"
    assert stored.error == "ConnectionError: PFT down"
    assert NOW + timedelta(seconds=2) <= stored.job.run_at <= NOW + timedelta(seconds=3)


async def test_one_off_job_fails_after_max_attempts_but_periodic_never_does() -> None:
    for periodic, expected in ((False, "failed"), (True, "pending")):
        store = InMemoryIngestion()
        await _put(store, NewJob(JobKind.GAP_RECOVERY, NOW))
        runner = _runner(store, ScriptedHandler(periodic, 99), handler_key(JobKind.GAP_RECOVERY))
        for _attempt in range(3):
            store.jobs[0].job = NewJob(JobKind.GAP_RECOVERY, NOW)  # «время пришло» для следующей попытки
            await runner.execute(10)
        assert store.jobs[0].status == expected


async def test_periodic_jobs_are_ensured_once() -> None:
    store = InMemoryIngestion()
    ensure = EnsurePeriodicJobs(store.unit_of_work, FixedClock())
    assert await ensure.execute() == 6
    assert await ensure.execute() == 0
    assert {stored.job.dedup_key for stored in store.jobs} == {
        "reconcile:units_state",
        "reconcile:units_registry",
        "reconcile:waiting_trips",
        "last_seen_flush",
        "liveness_check",
        "retention",
    }
    waiting = next(stored for stored in store.jobs if stored.job.dedup_key == "reconcile:waiting_trips")
    assert waiting.job.run_at == NOW + timedelta(minutes=5)  # после первой синхронизации реестра


async def test_jobs_interrupted_by_database_outage_return_soon_and_not_all_at_once_again() -> None:
    """Сбой БД на записи итога: вся пачка возвращается с паузой, а не ждёт конца аренды (10 минут)."""
    store = InMemoryIngestion()
    for unit in ("U1", "U2"):
        await _put(store, NewJob(JobKind.GAP_RECOVERY, NOW, {"unit_id": unit}))
    outage = {"active": False}

    def unit_of_work() -> FakeUnitOfWork:
        if outage["active"]:
            raise ConnectionError("нет БД")
        return store.unit_of_work()

    class OutageHandler(ScriptedHandler):
        async def execute(self, job: ClaimedJob) -> NewJob | None:
            outage["active"] = self.calls == 0
            return await super().execute(job)

    handler = OutageHandler(False, 0)
    runner = RunDueJobs(unit_of_work, {handler_key(JobKind.GAP_RECOVERY): handler}, FixedClock())
    for _attempt in range(2):  # второй круг: БД ещё лежит, задачи не забыты
        with pytest.raises(ConnectionError):
            await runner.execute(10)
    assert [stored.status for stored in store.jobs] == ["running", "running"]

    outage["active"] = False
    assert await runner.execute(10) == 0
    assert [stored.status for stored in store.jobs] == ["pending", "pending"]
    assert all(stored.job.run_at >= NOW + timedelta(seconds=2) for stored in store.jobs)
    assert handler.calls == 1
