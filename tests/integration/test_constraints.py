"""Ограничения схемы, на которые опираются следующие этапы: дедупликация, идемпотентность, отложенные задачи."""

import uuid

import asyncpg
import pytest


async def _alert_type(owner: asyncpg.Connection) -> None:
    await owner.execute(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, dedup_template) "
        "VALUES ('TEST-2', 'Тест', 'low', 0, 0, 'any', true, '{type_code}:trip:{trip_id}') ON CONFLICT DO NOTHING"
    )


async def _insert_alert(app: asyncpg.Connection, dedup_key: str, status: str) -> None:
    await app.execute(
        "INSERT INTO alerts (type_code, dedup_key, severity, status, triggered_at, directory_revision) "
        "VALUES ('TEST-2', $1, 'low', $2, now(), 0)",
        dedup_key,
        status,
    )


async def test_only_one_open_alert_per_dedup_key(owner: asyncpg.Connection, app: asyncpg.Connection) -> None:
    # FR-14: пока алерт открыт, второй с тем же ключом не создаётся; после закрытия — можно.
    await _alert_type(owner)
    dedup_key = f"TEST-2:trip:{uuid.uuid4()}"
    await _insert_alert(app, dedup_key, "resolved")
    await _insert_alert(app, dedup_key, "created")
    with pytest.raises(asyncpg.UniqueViolationError):
        await _insert_alert(app, dedup_key, "notified")


async def test_duplicate_message_is_detected_atomically(app: asyncpg.Connection) -> None:
    # NFR-2: INSERT ... ON CONFLICT DO NOTHING вместо SELECT-потом-INSERT (AGENTS 9.2).
    message_id = uuid.uuid4()
    statement = (
        "INSERT INTO processed_messages (message_id, message_time, source) "
        "VALUES ($1, '2026-11-30T10:00:00Z', 'pft') ON CONFLICT DO NOTHING RETURNING message_id"
    )
    assert await app.fetchval(statement, message_id) == message_id
    assert await app.fetchval(statement, message_id) is None


async def test_active_job_with_same_dedup_key_is_rejected(app: asyncpg.Connection) -> None:
    # NFR-4: эскалация одного назначения не может стоять в очереди дважды.
    dedup_key = f"escalation:{uuid.uuid4()}"
    statement = "INSERT INTO scheduled_jobs (kind, run_at, dedup_key, status) VALUES ('escalation', now(), $1, $2)"
    await app.execute(statement, dedup_key, "done")
    await app.execute(statement, dedup_key, "pending")
    with pytest.raises(asyncpg.UniqueViolationError):
        await app.execute(statement, dedup_key, "pending")


async def test_due_jobs_are_claimed_without_double_pickup(app: asyncpg.Connection, owner: asyncpg.Connection) -> None:
    # Две реплики воркера: вторая не видит задачу, которую уже держит первая (SKIP LOCKED).
    job_id = await app.fetchval("INSERT INTO scheduled_jobs (kind, run_at) VALUES ('reconcile', now()) RETURNING id")
    claim = "SELECT id FROM scheduled_jobs WHERE id = $1 AND status = 'pending' FOR UPDATE SKIP LOCKED"
    async with app.transaction():
        assert await app.fetchval(claim, job_id) == job_id
        assert await owner.fetchval(claim, job_id) is None


async def test_temperature_range_must_be_ordered(owner: asyncpg.Connection) -> None:
    trip_id = await owner.fetchval(
        "INSERT INTO trips (tms_trip_id, status, planned_start, snapshot_version) "
        "VALUES ($1, 'open', now(), now()) RETURNING id",
        str(uuid.uuid4()),
    )
    leg_id = await owner.fetchval(
        "INSERT INTO trip_legs (trip_id, tms_leg_id, tms_order_id, sequence) VALUES ($1, 'L1', 'O1', 1) RETURNING id",
        trip_id,
    )
    with pytest.raises(asyncpg.CheckViolationError):
        await owner.execute(
            "INSERT INTO trip_criteria (trip_leg_id, compartment, temp_min, temp_max) VALUES ($1, 1, 8, 2)", leg_id
        )
