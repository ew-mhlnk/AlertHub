"""Приёмка этапа 6 (ТЗ 9) на настоящей БД: POST /api/v1/checks/trip (FR-20, FR-21; FR-5, FR-6; AGENTS 4, п. 9).

«Проверка рейса с просроченной страховкой прицепа возвращает проблему и создаёт алерт.» TmsBridge — тестовый
эндпоинт документов: тест задаёт документы и может «уронить» источник (503 и TECH-DOCS).
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import asyncpg
import httpx
import pytest

from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.documents_parameters import SqlDocumentsParameters
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.documents.tms_bridge import TmsBridgeDocuments, build_documents_client, load_documents_validator
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import create_app
from alert_hub.api.services import ApiPorts, MessengerSecrets, build_api_services
from alert_hub.application.use_cases.documents_assembly import DocumentsParts, build_documents_services
from helpers.api_guards import sql_guards
from helpers.contracts import CONTRACTS_DIR
from helpers.database import MigratedDatabase
from helpers.documents_bridge import Document, DocumentsBridge, running_documents_bridge
from helpers.ingestion_stack import TEST_SECURITY

TOKENS = HmacTokenHasher(TEST_SECURITY.hash_key)
URL = "/api/v1/checks/trip"


@dataclass
class DocumentsApi:
    """Клиент API, ключ со scope checks:write и тестовый TmsBridge."""

    client: httpx.AsyncClient
    headers: dict[str, str]
    bridge: DocumentsBridge


@pytest.fixture
async def documents_api(test_database: MigratedDatabase, owner: asyncpg.Connection) -> AsyncIterator[DocumentsApi]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    unit_of_work = lambda: SqlIngestionUnitOfWork(engine, "test-api", timedelta(minutes=1))  # noqa: E731
    bridge = DocumentsBridge()
    async with running_documents_bridge(bridge) as bridge_url, build_documents_client(bridge_url, 3.0) as http:
        documents = build_documents_services(
            DocumentsParts(unit_of_work, TmsBridgeDocuments(http, load_documents_validator(CONTRACTS_DIR)),
                           SqlDocumentsParameters(engine, 0.0), SystemClock())
        )  # fmt: skip
        ports = ApiPorts(unit_of_work, SqlApiClients(engine), TOKENS, SystemClock(), unit_of_work,
                         SqlAlertQueries(engine), unit_of_work, documents.check)  # fmt: skip
        services = build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine))
        app = create_app(probes=(), health_timeout_sec=1, services=services)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            yield DocumentsApi(client, {"X-Api-Key": await _client_key(owner, "checks:write")}, bridge)
    await engine.dispose()


async def _client_key(owner: asyncpg.Connection, scope: str) -> str:
    api_key = f"tms-key-{uuid4().hex}"
    await owner.execute(
        "INSERT INTO api_clients (name, key_hash, scopes) VALUES ('tms', $1, ARRAY[$2])", TOKENS.hash(api_key), scope
    )
    return api_key


def _crew() -> dict[str, str]:
    suffix = uuid4().hex[:6]
    return {"driver_tms_employee_id": f"D{suffix}", "tractor_id": f"A{suffix}", "trailer_id": f"P{suffix}"}


def _today() -> datetime:
    return datetime.now(UTC)


async def _open_alerts(app: asyncpg.Connection, dedup_key: str) -> list[asyncpg.Record]:
    return await app.fetch(
        "SELECT id, type_code, status FROM alerts WHERE dedup_key = $1 AND status NOT IN ('resolved', 'auto_resolved')",
        dedup_key,
    )


async def _timeline(app: asyncpg.Connection, alert_id: object) -> list[tuple[str, str | None]]:
    # Только записи проверок: без них в журнале ещё «некому сообщить», если диспетчер не назначен.
    rows = await app.fetch(
        "SELECT event, payload ->> 'documents' AS documents FROM alert_timeline "
        "WHERE alert_id = $1 AND payload ? 'documents' ORDER BY recorded_at",
        alert_id,
    )
    return [(row["event"], row["documents"]) for row in rows]


async def test_expired_trailer_insurance_returns_problem_and_creates_alert(
    documents_api: DocumentsApi, app: asyncpg.Connection
) -> None:
    crew, tms_trip_id = _crew(), f"K{uuid4().hex[:8]}"
    yesterday = (_today() + timedelta(hours=3)).date() - timedelta(days=1)  # «вчера» по Минску
    documents_api.bridge.set_documents(Document("trailer", crew["trailer_id"], "INSURANCE", yesterday, 10))
    body = {**crew, "tms_trip_id": tms_trip_id}
    response = await documents_api.client.post(URL, json=body, headers=documents_api.headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["ok"] is False
    assert result["problems"] == [
        {"subject_kind": "trailer", "subject_id": crew["trailer_id"], "document_type": "INSURANCE",
         "valid_until": yesterday.isoformat(), "problem": "expired"},
    ]  # fmt: skip
    alerts = await _open_alerts(app, f"FR-5:trip:{tms_trip_id}")
    assert [(str(row["id"]), row["type_code"]) for row in alerts] == [(result["alert_id"], "FR-5")]
    # Повторная проверка того же рейса не плодит алерты (FR-14): запись в журнал того же алерта.
    again = await documents_api.client.post(URL, json=body, headers=documents_api.headers)
    assert again.json()["alert_id"] == result["alert_id"]
    described = f"trailer {crew['trailer_id']} INSURANCE до {yesterday.isoformat()}"
    assert await _timeline(app, alerts[0]["id"]) == [("created", described), ("violation_repeated", described)]
    assert documents_api.bridge.requests[-1] == {
        "driver": crew["driver_tms_employee_id"], "tractor": crew["tractor_id"], "trailer": crew["trailer_id"],
    }  # fmt: skip


async def test_expired_and_expiring_give_two_alerts_and_answer_with_fr5(
    documents_api: DocumentsApi, app: asyncpg.Connection
) -> None:
    crew = _crew()
    today = (_today() + timedelta(hours=3)).date()
    documents_api.bridge.set_documents(
        Document("tractor", crew["tractor_id"], "INSURANCE", today + timedelta(days=5), 10),
        Document("driver", crew["driver_tms_employee_id"], "MED", today - timedelta(days=3)),
    )
    response = await documents_api.client.post(URL, json=crew, headers=documents_api.headers)
    result = response.json()
    assert sorted(problem["problem"] for problem in result["problems"]) == ["expired", "expiring"]
    crew_key = f"{crew['driver_tms_employee_id']}/{crew['tractor_id']}/{crew['trailer_id']}"
    expired = await _open_alerts(app, f"FR-5:crew:{crew_key}")  # без номера рейса — ключ по экипажу
    expiring = await _open_alerts(app, f"FR-6:crew:{crew_key}")
    assert len(expired) == 1 and len(expiring) == 1
    assert result["alert_id"] == str(expired[0]["id"])


async def test_clean_check_is_audited_without_alert(documents_api: DocumentsApi, app: asyncpg.Connection) -> None:
    crew, tms_trip_id = _crew(), f"K{uuid4().hex[:8]}"
    far = (_today() + timedelta(days=365)).date()
    documents_api.bridge.set_documents(Document("trailer", crew["trailer_id"], "INSURANCE", far, 10))
    planned = (_today() + timedelta(days=2)).isoformat()
    body = {**crew, "tms_trip_id": tms_trip_id, "planned_start": planned}
    response = await documents_api.client.post(URL, json=body, headers=documents_api.headers)
    assert response.json() == {"ok": True, "problems": [], "alert_id": None}
    audit = await app.fetchrow(
        "SELECT action, actor_type FROM audit_log WHERE target_type = 'trip' AND target_id = $1", tms_trip_id
    )
    assert (audit["action"], audit["actor_type"]) == ("documents.checked", "api_client")
    assert await app.fetchval("SELECT count(*) FROM alerts WHERE dedup_key LIKE $1", f"%{tms_trip_id}") == 0


async def test_type_switched_off_in_console_gives_no_problem(
    documents_api: DocumentsApi, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    # Тип выключили в консоли после тревоги: проверка его больше не видит (D-23). Уже открытый алерт закрывают
    # вручную, как любой FR-5: в журнал он ничего нового не получает.
    crew, tms_trip_id = _crew(), f"K{uuid4().hex[:8]}"
    yesterday = (_today() + timedelta(hours=3)).date() - timedelta(days=1)
    documents_api.bridge.set_documents(Document("driver", crew["driver_tms_employee_id"], "Польская виза D", yesterday))
    body = {**crew, "tms_trip_id": tms_trip_id}
    first = await documents_api.client.post(URL, json=body, headers=documents_api.headers)
    assert first.json()["ok"] is False
    set_types = "UPDATE parameters SET value = $1::jsonb WHERE key = 'documents_unchecked_types'"
    await owner.execute(set_types, '{"driver": ["Польская виза D"]}')
    try:
        second = await documents_api.client.post(URL, json=body, headers=documents_api.headers)
    finally:
        await owner.execute(set_types, '{"driver": [], "tractor": [], "trailer": []}')
    assert second.json() == {"ok": True, "problems": [], "alert_id": None}
    [alert] = await _open_alerts(app, f"FR-5:trip:{tms_trip_id}")
    assert [event for event, _documents in await _timeline(app, alert["id"])] == ["created"]


async def test_unavailable_source_gives_503_and_tech_docs_until_it_answers(
    documents_api: DocumentsApi, app: asyncpg.Connection
) -> None:
    documents_api.bridge.available = False
    response = await documents_api.client.post(URL, json=_crew(), headers=documents_api.headers)
    assert response.status_code == 503
    assert response.json()["code"] == "documents_unavailable"
    assert len(await _open_alerts(app, "TECH-DOCS:source")) == 1
    documents_api.bridge.available = True
    recovered = await documents_api.client.post(URL, json=_crew(), headers=documents_api.headers)
    assert recovered.status_code == 200
    assert await _open_alerts(app, "TECH-DOCS:source") == []


async def test_scope_and_request_are_checked(documents_api: DocumentsApi, owner: asyncpg.Connection) -> None:
    foreign = {"X-Api-Key": await _client_key(owner, "reactions:write")}
    assert (await documents_api.client.post(URL, json=_crew())).status_code == 401
    assert (await documents_api.client.post(URL, json=_crew(), headers=foreign)).status_code == 403
    no_trailer = {key: value for key, value in _crew().items() if key != "trailer_id"}
    assert (await documents_api.client.post(URL, json=no_trailer, headers=documents_api.headers)).status_code == 400
    naive = {**_crew(), "planned_start": "2030-01-01T00:00:00"}
    assert (await documents_api.client.post(URL, json=naive, headers=documents_api.headers)).status_code == 400
