"""Справочники из миграций проходят новые проверки; очистка scheduled_jobs и индексы (FR-11; AGENTS 4, пп. 22, 23)."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db import retention
from alert_hub.adapters.db.admin_unit_of_work import SqlAdminUnitOfWork
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.retention import SqlRetention
from alert_hub.adapters.directories.json_schemas import JsonSchemaDirectories
from alert_hub.application.ports.retention import RetentionPolicy
from alert_hub.domain.directories.consistency import consistency_problems
from alert_hub.domain.directories.names import DirectoryName
from helpers.contracts import CONTRACTS_DIR
from helpers.database import MigratedDatabase

NOW = datetime.now(UTC)
OLD, FRESH = NOW - timedelta(days=40), NOW - timedelta(days=1)


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield engine
    await engine.dispose()


@pytest.mark.parametrize("name", list(DirectoryName))
async def test_directory_from_migrations_can_be_saved_back(engine: AsyncEngine, name: DirectoryName) -> None:
    async with SqlAdminUnitOfWork(engine) as store:
        items = await store.directories.items(name)
    normalized = JsonSchemaDirectories(CONTRACTS_DIR).normalize(name, items)
    assert consistency_problems(name, normalized) == []


async def test_only_old_finished_jobs_are_deleted(
    engine: AsyncEngine, app: asyncpg.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(retention, "JOBS_BATCH", 2)  # три старые задачи — больше одной пачки
    marker = str(uuid4())
    rows = [("done", OLD), ("failed", OLD), ("cancelled", OLD), ("pending", OLD), ("running", OLD), ("done", FRESH)]
    for status, updated_at in rows:
        await app.execute(
            "INSERT INTO scheduled_jobs (kind, run_at, status, updated_at, arguments, locked_until) "
            "VALUES ('reconcile', now() + interval '1 day', $1, $2, $3, now() + interval '1 day')",
            status, updated_at, json.dumps({"marker": marker}),
        )  # fmt: skip
    policies = {policy.data_kind: policy for policy in await SqlRetention(engine).policies()}
    assert policies["scheduled_jobs"] == RetentionPolicy("scheduled_jobs", timedelta(days=30))
    removed = await SqlRetention(engine).purge(policies["scheduled_jobs"], NOW - timedelta(days=30))
    left = await app.fetch("SELECT status FROM scheduled_jobs WHERE arguments->>'marker' = $1 ORDER BY 1", marker)
    await app.execute("DELETE FROM scheduled_jobs WHERE arguments->>'marker' = $1", marker)
    assert removed is not None and removed >= 3
    assert [row["status"] for row in left] == ["done", "pending", "running"]


async def test_webhook_history_and_cleanup_use_indexes(app: asyncpg.Connection) -> None:
    history = (
        "SELECT id FROM scheduled_jobs WHERE kind = 'send_webhook' AND arguments->>'scope' = 'webhook_delivery' "
        "AND arguments->>'subscription_id' = 'x' ORDER BY created_at DESC, id DESC LIMIT 50"
    )
    cleanup = (
        "SELECT id FROM scheduled_jobs WHERE status IN ('done', 'failed', 'cancelled') "
        "AND updated_at < now() - interval '30 days' LIMIT 10000"
    )
    # Таблица в тесте маленькая: без запрета планировщик выбрал бы полный просмотр.
    async with app.transaction():
        await app.execute("SET LOCAL enable_seqscan = off")
        plans = ["\n".join(row[0] for row in await app.fetch(f"EXPLAIN {query}")) for query in (history, cleanup)]
    assert "ix_scheduled_jobs_webhook_deliveries" in plans[0] and "Sort" not in plans[0]
    assert "ix_scheduled_jobs_finished" in plans[1]
