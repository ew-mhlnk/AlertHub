"""POST /api/v1/events на настоящей БД: режим обслуживания из внешней системы (ТЗ 7.1; FR-16; NFR-2).

Событие применяется ровно один раз по (source, event_id); неизвестный тип — 422, а не тихий приём.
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
    queries = SqlAlertQueries(engine)
    ports = ApiPorts(unit_of_work, SqlApiClients(engine), TOKENS, SystemClock(), unit_of_work, queries, unit_of_work)
    services = build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine))
    app = create_app(probes=(), health_timeout_sec=1, services=services)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield client
    await engine.dispose()


@pytest.fixture
async def writer(owner: asyncpg.Connection) -> dict[str, str]:
    api_key = f"events-key-{uuid4().hex}"
    await owner.execute("INSERT INTO api_clients (name, key_hash, scopes) VALUES ('service-desk', $1, $2)",
                        TOKENS.hash(api_key), ["events:write"])  # fmt: skip
    return {"X-Api-Key": api_key}


def _event(event_type: str, unit_id: str, **payload: object) -> dict[str, object]:
    return {
        "event_id": f"evt-{uuid4().hex}",
        "source": "service_desk",
        "type": event_type,
        "occurred_at": datetime.now(UTC).isoformat(),
        "subject": {"kind": "unit", "id": unit_id},
        "payload": payload,
    }


async def test_maintenance_event_is_applied_once(
    api: httpx.AsyncClient, writer: dict[str, str], owner: asyncpg.Connection, app: asyncpg.Connection
) -> None:
    unit_id = f"E-{uuid4().hex[:8]}"
    await owner.execute("INSERT INTO units (unit_id) VALUES ($1)", unit_id)
    until = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    event = _event("unit.maintenance_started", unit_id, reason="замена компрессора", until=until)

    first = await api.post("/api/v1/events", json=event, headers=writer)
    assert first.status_code == 202 and first.json() == {"event_id": event["event_id"], "duplicate": False}
    repeat = await api.post("/api/v1/events", json=event, headers=writer)
    assert repeat.status_code == 202 and repeat.json()["duplicate"] is True
    unit = await app.fetchrow("SELECT maintenance_mode, maintenance_reason FROM units WHERE unit_id = $1", unit_id)
    assert (unit["maintenance_mode"], unit["maintenance_reason"]) == (True, "замена компрессора")
    audits = await app.fetchval("SELECT count(*) FROM audit_log WHERE target_type = 'unit' AND target_id = $1", unit_id)
    assert audits == 1  # повтор ничего не изменил

    finished = await api.post("/api/v1/events", json=_event("unit.maintenance_finished", unit_id), headers=writer)
    assert finished.status_code == 202
    assert await app.fetchval("SELECT maintenance_mode FROM units WHERE unit_id = $1", unit_id) is False


async def test_bad_events_are_rejected(api: httpx.AsyncClient, writer: dict[str, str]) -> None:
    unknown_type = await api.post("/api/v1/events", json=_event("unit.painted", "E-1"), headers=writer)
    assert unknown_type.status_code == 422 and unknown_type.json()["code"] == "invalid_event"
    naive_until = _event("unit.maintenance_started", "E-1", until="2026-12-01T10:00:00")
    assert (await api.post("/api/v1/events", json=naive_until, headers=writer)).status_code == 422
    unknown_unit = _event("unit.maintenance_started", f"NOPE-{uuid4().hex[:6]}")
    assert (await api.post("/api/v1/events", json=unknown_unit, headers=writer)).status_code == 404
    no_scope = await api.post("/api/v1/events", json=_event("unit.maintenance_finished", "E-1"),
                              headers={"X-Api-Key": "wrong"})  # fmt: skip
    assert no_scope.status_code == 401
