"""PUT /api/v1/units/{unit_id}/maintenance на настоящей БД (FR-16; AGENTS 4, п. 12).

Режим включает оператор через API с причиной и необязательным сроком; каждое изменение пишется в AuditLog,
срок снятия — задачей в scheduled_jobs. Без scope units:manage — 403, неизвестный трекер — 404.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import asyncpg
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import create_app
from alert_hub.api.services import ApiPorts, MessengerSecrets, build_api_services
from helpers.api_guards import sql_guards
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import TEST_SECURITY

TOKENS = HmacTokenHasher(TEST_SECURITY.hash_key)


@pytest.fixture
async def api(test_database: MigratedDatabase) -> AsyncIterator[httpx.AsyncClient]:
    engine: AsyncEngine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    unit_of_work = lambda: SqlIngestionUnitOfWork(engine, "test-api", timedelta(minutes=1))  # noqa: E731
    ports = ApiPorts(
        unit_of_work, SqlApiClients(engine), TOKENS, SystemClock(), unit_of_work, SqlAlertQueries(engine), unit_of_work
    )
    app = create_app(
        probes=(),
        health_timeout_sec=1,
        services=build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine)),
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield client
    await engine.dispose()


async def _client_key(owner: asyncpg.Connection, scope: str) -> str:
    api_key = f"ops-key-{uuid4().hex}"
    await owner.execute(
        "INSERT INTO api_clients (name, key_hash, scopes) VALUES ('ops', $1, ARRAY[$2])", TOKENS.hash(api_key), scope
    )
    return api_key


async def _unit(owner: asyncpg.Connection) -> str:
    unit_id = f"M-{uuid4().hex[:8]}"
    await owner.execute("INSERT INTO units (unit_id) VALUES ($1)", unit_id)
    return unit_id


async def _audit_actions(app: asyncpg.Connection, unit_id: str) -> list[tuple[str, str]]:
    rows = await app.fetch(
        "SELECT action, actor_type FROM audit_log WHERE target_type = 'unit' AND target_id = $1 ORDER BY occurred_at",
        unit_id,
    )
    return [(row["action"], row["actor_type"]) for row in rows]


async def test_maintenance_is_set_audited_and_scheduled_to_expire(
    api: httpx.AsyncClient, owner: asyncpg.Connection, app: asyncpg.Connection
) -> None:
    unit_id = await _unit(owner)
    headers = {"X-Api-Key": await _client_key(owner, "units:manage")}
    until = datetime.now(UTC) + timedelta(days=2)
    body = {"enabled": True, "reason": "ремонт холодильной установки", "until": until.isoformat()}
    response = await api.put(f"/api/v1/units/{unit_id}/maintenance", json=body, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["maintenance_mode"] is True
    unit = await app.fetchrow("SELECT maintenance_mode, maintenance_reason FROM units WHERE unit_id = $1", unit_id)
    assert (unit["maintenance_mode"], unit["maintenance_reason"]) == (True, "ремонт холодильной установки")
    job = await app.fetchrow(
        "SELECT run_at, status FROM scheduled_jobs WHERE dedup_key = $1", f"maintenance_expiry:{unit_id}"
    )
    assert job["status"] == "pending" and abs(job["run_at"] - until) < timedelta(seconds=1)

    cleared = await api.put(f"/api/v1/units/{unit_id}/maintenance",
                            json={"enabled": False, "reason": "вернули на линию"}, headers=headers)  # fmt: skip
    assert cleared.status_code == 200 and cleared.json()["maintenance_mode"] is False
    assert await _audit_actions(app, unit_id) == [
        ("maintenance.set", "api_client"),
        ("maintenance.cleared", "api_client"),
    ]
    monitoring_since = await app.fetchval("SELECT monitoring_since FROM units WHERE unit_id = $1", unit_id)
    assert datetime.now(UTC) - monitoring_since < timedelta(minutes=1)  # отсчёт молчания заново после ремонта


async def test_maintenance_rejects_foreign_scope_unknown_unit_and_bad_requests(
    api: httpx.AsyncClient, owner: asyncpg.Connection
) -> None:
    unit_id = await _unit(owner)
    manage = {"X-Api-Key": await _client_key(owner, "units:manage")}
    foreign = {"X-Api-Key": await _client_key(owner, "reactions:write")}
    body = {"enabled": True, "reason": "ремонт"}
    url = f"/api/v1/units/{unit_id}/maintenance"
    assert (await api.put(url, json=body)).status_code == 401
    assert (await api.put(url, json=body, headers=foreign)).status_code == 403
    assert (await api.put("/api/v1/units/NO-SUCH-UNIT/maintenance", json=body, headers=manage)).status_code == 404
    past = {**body, "until": (datetime.now(UTC) - timedelta(hours=1)).isoformat()}
    assert (await api.put(url, json=past, headers=manage)).status_code == 400
    naive = {**body, "until": "2030-01-01T00:00:00"}
    assert (await api.put(url, json=naive, headers=manage)).status_code == 400  # время без пояса (NFR-6)
    assert await owner.fetchval("SELECT maintenance_mode FROM units WHERE unit_id = $1", unit_id) is False
