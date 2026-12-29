"""Доказательства алерта, группы типов и срок ответа через API на настоящей БД (FR-1, FR-2, FR-40; AGENTS 4, п. 16)."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import create_app
from alert_hub.api.services import ApiPorts, MessengerSecrets, build_api_services
from helpers.api_guards import sql_guards
from helpers.contracts import load_openapi
from helpers.database import MigratedDatabase
from helpers.escalation_db import ShiftedClock, create_ladder, open_ladder_alert
from helpers.ingestion_stack import TEST_SECURITY

TOKENS = HmacTokenHasher(TEST_SECURITY.hash_key)
T0 = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=1)
MINSK = (53.9, 27.5667)


@dataclass(frozen=True)
class Seed:
    """Алерт FR-1 или FR-2 с рейсом и трекером; показания добавляет тест."""

    alert_id: UUID
    unit_id: str


@pytest.fixture
async def api(test_database: MigratedDatabase, owner: asyncpg.Connection) -> AsyncIterator[httpx.AsyncClient]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    unit_of_work = lambda: SqlIngestionUnitOfWork(engine, "test-api", timedelta(minutes=1))  # noqa: E731
    ports = ApiPorts(unit_of_work, SqlApiClients(engine), TOKENS, SystemClock(), unit_of_work,
                     SqlAlertQueries(engine), unit_of_work)  # fmt: skip
    app = create_app((), 1, services=build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine)))
    api_key = f"evidence-key-{uuid4().hex}"
    await owner.execute("INSERT INTO api_clients (name, key_hash, scopes) VALUES ('evidence', $1, $2)",
                        TOKENS.hash(api_key), ["alerts:read"])  # fmt: skip
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers={"X-Api-Key": api_key}) as client:
        yield client
    await engine.dispose()


async def _seed(owner: asyncpg.Connection, type_code: str) -> Seed:
    unit_id, tms_leg_id = f"E{uuid4().hex[:8]}", uuid4().hex[:8]
    await owner.execute("INSERT INTO units (unit_id) VALUES ($1)", unit_id)
    trip_id = await owner.fetchval(
        "INSERT INTO trips (tms_trip_id, status, planned_start, snapshot_version) VALUES ($1, 'open', now(), now()) "
        "RETURNING id", uuid4().hex[:9],
    )  # fmt: skip
    leg_id = await owner.fetchval(
        "INSERT INTO trip_legs (trip_id, tms_leg_id, tms_order_id, sequence, status) "
        "VALUES ($1, $2, 'O', 1, 'pending') RETURNING id", trip_id, tms_leg_id,
    )  # fmt: skip
    for kind, lat in (("loading", 52.0), ("unloading", MINSK[0])):
        await owner.execute(
            "INSERT INTO geofences (trip_leg_id, kind, center_lat, center_lon, radius_m, area) "
            "VALUES ($1, $2, $3, $4, 300, '{}')", leg_id, kind, lat, MINSK[1],
        )  # fmt: skip
    snapshot = f'{{"tms_leg_id": "{tms_leg_id}", "temp_min": 2, "temp_max": 6, "setpoint": 4}}'
    alert_id = await owner.fetchval(
        "INSERT INTO alerts (type_code, dedup_key, severity, status, triggered_at, directory_revision, trip_id, "
        "unit_id, compartment, criteria_snapshot) VALUES ($1, $2, 'critical', 'created', $3, 0, $4, $5, 1, "
        "CAST($6::text AS jsonb)) RETURNING id",
        type_code, uuid4().hex, T0, trip_id, unit_id, snapshot,
    )  # fmt: skip
    return Seed(alert_id, unit_id)


async def _evidence(owner: asyncpg.Connection, seed: Seed, at: datetime, value: float | None) -> UUID:
    message_id = uuid4()
    await owner.execute(
        "INSERT INTO alert_evidence (id, alert_id, recorded_at, received_at, compartment, sensor, numeric_value, "
        "state_value, message_id) VALUES (gen_random_uuid(), $1, $2, $2, 1, 'S1', $3, $4, $5)",
        seed.alert_id, at, value, None if value is not None else "open", message_id,
    )  # fmt: skip
    return message_id


def _assert_matches_contract(body: object, schema: str) -> None:
    document = Resource.from_contents(load_openapi(), default_specification=DRAFT202012)
    registry: Registry[object] = Registry().with_resource("urn:openapi", document)
    Draft202012Validator({"$ref": f"urn:openapi#/components/schemas/{schema}"}, registry=registry).validate(body)


async def test_temperature_evidence_has_norm_and_keeps_the_peak(
    api: httpx.AsyncClient, owner: asyncpg.Connection
) -> None:
    seed = await _seed(owner, "FR-1")
    for index in range(900):
        value = 14.2 if index == 501 else 5.0 + (index % 3) / 10
        await _evidence(owner, seed, T0 + timedelta(seconds=(index - 300) * 2), value)
    response = await api.get(f"/api/v1/alerts/{seed.alert_id}/evidence")
    assert response.status_code == 200, response.text
    body = response.json()
    _assert_matches_contract(body, "AlertEvidence")
    assert body["norm"] == {"metric": "temperature", "low": 2, "high": 6, "setpoint": 4}
    assert body["points_total"] == 900 and len(body["points"]) <= 402
    assert max(point["value"] for point in body["points"]) == 14.2
    times = [datetime.fromisoformat(point["recorded_at"]) for point in body["points"]]
    assert times == sorted(times) and T0 in times and times[-1] == T0 + timedelta(seconds=599 * 2)
    assert body["position"] is None


async def test_door_evidence_has_position_and_distance_to_nearest_site(
    api: httpx.AsyncClient, owner: asyncpg.Connection
) -> None:
    seed = await _seed(owner, "FR-2")
    message_id = await _evidence(owner, seed, T0, None)
    lat = MINSK[0] + 0.0378  # около 4,2 км к северу от выгрузки
    await owner.execute(
        "INSERT INTO telemetry_readings (message_id, unit_id, signal, sensor, state_value, lat, lon, recorded_at, "
        "received_at) VALUES ($1, $2, 'door', 'S1', 'open', $3, $4, $5, $5)",
        message_id, seed.unit_id, lat, MINSK[1], T0,
    )  # fmt: skip
    body = (await api.get(f"/api/v1/alerts/{seed.alert_id}/evidence")).json()
    _assert_matches_contract(body, "AlertEvidence")
    assert body["norm"] is None and body["points"] == []
    assert (body["position"]["lat"], body["position"]["lon"]) == (lat, MINSK[1])
    site = body["position"]["nearest_site"]
    assert site["kind"] == "unloading" and site["distance_m"] == pytest.approx(4200, abs=10)
    assert (await api.get(f"/api/v1/alerts/{uuid4()}/evidence")).status_code == 404


async def test_list_filters_by_category_and_severity(api: httpx.AsyncClient, owner: asyncpg.Connection) -> None:
    door, document = await _seed(owner, "FR-2"), await _seed(owner, "FR-5")

    async def listed(seed: Seed, **params: str) -> list[tuple[str, str]]:
        response = await api.get("/api/v1/alerts", params={"unit_id": seed.unit_id, **params})
        assert response.status_code == 200, response.text
        _assert_matches_contract(response.json(), "AlertPage")
        return [(item["id"], item["category"]) for item in response.json()["items"]]

    assert await listed(door, category="cargo,link") == [(str(door.alert_id), "cargo")]
    assert await listed(document, category="cargo,link") == []
    assert await listed(document, category="documents") == [(str(document.alert_id), "documents")]
    assert len(await listed(door, severity="critical")) == 1 and await listed(door, severity="low") == []
    assert (await api.get("/api/v1/alerts", params={"category": "lost"})).status_code == 400


async def test_card_shows_current_deadline_and_next_levels(
    api: httpx.AsyncClient, owner: asyncpg.Connection, test_database: MigratedDatabase
) -> None:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    try:
        ladder = await create_ladder(owner)
        alert_id = await open_ladder_alert(engine, ladder, ShiftedClock(timedelta(minutes=5)))
    finally:
        await engine.dispose()
    card = (await api.get(f"/api/v1/alerts/{alert_id}")).json()
    _assert_matches_contract(card, "AlertDetails")
    [driver] = card["assignments"]
    assert (driver["role"], driver["sla_sec"]) == ("driver", 900)
    assert card["response_deadline"] == {"level": 0, "due_at": driver["sla_deadline"], "sla_sec": 900}
    assert card["next_levels"] == [{"level": 1, "role": "manager", "sla_sec": 900}]
    assert card["category"] == "service"
    [row] = (await api.get("/api/v1/alerts", params={"type_code": ladder.code})).json()["items"]
    assert row["response_deadline"] == card["response_deadline"]


async def test_order_requests_have_own_group_and_manager_name(
    api: httpx.AsyncClient, owner: asyncpg.Connection
) -> None:
    seed, suffix = await _seed(owner, "TECH-TRIP-DATES"), uuid4().hex[:8]
    for level, role, status in ((0, "manager", "reassigned"), (0, "manager", "pending"), (1, "dispatcher", "pending")):
        employee_id = await owner.fetchval(
            "INSERT INTO employees (tabn_hash, full_name) VALUES ($1, $2) RETURNING id",
            f"{role}-{status}-{suffix}", f"{role} {status}",
        )  # fmt: skip
        await owner.execute(
            "INSERT INTO alert_assignments (alert_id, employee_id, level, required, status, sla_deadline, role, "
            "sla_sec, channels) VALUES ($1, $2, $3, true, $4, now(), $5, 1800, '{mail}')",
            seed.alert_id, employee_id, level, status, role,
        )  # fmt: skip
    response = await api.get("/api/v1/alerts", params={"unit_id": seed.unit_id, "category": "order"})
    _assert_matches_contract(response.json(), "AlertPage")
    [row] = response.json()["items"]
    assert (row["category"], row["manager_name"]) == ("order", "manager pending")
