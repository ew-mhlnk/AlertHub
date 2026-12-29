"""Чтение алертов, «мои алерты» и повтор уведомления через API на настоящей БД (ТЗ 7.1, 7.2; D-2; AGENTS 4, п. 21).

Алерты открываются тем же сценарием, что и в обработчике правил; списки читаются страницами по курсору.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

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
from helpers.escalation_db import Ladder, ShiftedClock, create_ladder, open_ladder_alert
from helpers.ingestion_stack import TEST_SECURITY

TOKENS = HmacTokenHasher(TEST_SECURITY.hash_key)


@dataclass(frozen=True)
class Scene:
    api: httpx.AsyncClient
    engine: AsyncEngine


@pytest.fixture
async def scene(test_database: MigratedDatabase) -> AsyncIterator[Scene]:
    engine: AsyncEngine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    unit_of_work = lambda: SqlIngestionUnitOfWork(engine, "test-api", timedelta(minutes=1))  # noqa: E731
    queries = SqlAlertQueries(engine)
    ports = ApiPorts(unit_of_work, SqlApiClients(engine), TOKENS, SystemClock(), unit_of_work, queries, unit_of_work)
    services = build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine))
    app = create_app(probes=(), health_timeout_sec=1, services=services)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield Scene(client, engine)
    await engine.dispose()


async def _key(owner: asyncpg.Connection, scopes: list[str], system: str | None = None) -> dict[str, str]:
    api_key = f"reads-key-{uuid4().hex}"
    await owner.execute(
        "INSERT INTO api_clients (name, key_hash, scopes, identity_system) VALUES ('reads', $1, $2, $3)",
        TOKENS.hash(api_key), scopes, system,
    )  # fmt: skip
    return {"X-Api-Key": api_key}


async def _ladder_alert(owner: asyncpg.Connection, engine: AsyncEngine) -> tuple[Ladder, UUID]:
    ladder = await create_ladder(owner)
    return ladder, await open_ladder_alert(engine, ladder, ShiftedClock(timedelta(minutes=5)))


async def _all_pages(api: httpx.AsyncClient, url: str, headers: dict[str, str]) -> list[str]:
    ids, cursor = [], None
    while True:
        params = {"limit": "1"} if cursor is None else {"limit": "1", "cursor": cursor}
        # params= в httpx заменяет всю строку запроса, поэтому фильтр из url склеиваем с курсором сами.
        response = await api.get(httpx.URL(url).copy_merge_params(params), headers=headers)
        assert response.status_code == 200, response.text
        ids += [item["id"] for item in response.json()["items"]]
        cursor = response.json()["next_cursor"]
        if cursor is None:
            return ids


async def test_alert_list_filters_and_cursor_pages(scene: Scene, owner: asyncpg.Connection) -> None:
    ladder, first = await _ladder_alert(owner, scene.engine)
    reader = await _key(owner, ["alerts:read"])
    closer = await _key(owner, ["alerts:close"])
    closed = await scene.api.post(f"/api/v1/alerts/{first}/close", json={"reason": "проверка"}, headers=closer)
    assert closed.status_code == 200, closed.text
    second = await open_ladder_alert(scene.engine, ladder, ShiftedClock(timedelta(minutes=1)))

    pages = await _all_pages(scene.api, f"/api/v1/alerts?type_code={ladder.code}", reader)
    assert pages == [str(second), str(first)]  # от новых к старым, без дублей и пропусков
    oldest_first = f"/api/v1/alerts?type_code={ladder.code}&sort=triggered_at&order=asc"
    assert await _all_pages(scene.api, oldest_first, reader) == [str(first), str(second)]
    resolved = await scene.api.get("/api/v1/alerts", params={"type_code": ladder.code, "status": "resolved"},
                                   headers=reader)  # fmt: skip
    assert [item["id"] for item in resolved.json()["items"]] == [str(first)]
    tms_trip_id = await owner.fetchval("SELECT tms_trip_id FROM trips WHERE id = $1", ladder.trip_id)
    by_trip = await scene.api.get("/api/v1/alerts", params={"tms_trip_id": tms_trip_id}, headers=reader)
    assert {item["id"] for item in by_trip.json()["items"]} == {str(first), str(second)}


async def test_bad_filters_and_cursor_are_400(scene: Scene, owner: asyncpg.Connection) -> None:
    reader = await _key(owner, ["alerts:read"])
    for params in ({"status": "lost"}, {"cursor": "garbage"}, {"sort": "lost"}, {"limit": "500"}):
        response = await scene.api.get("/api/v1/alerts", params=params, headers=reader)
        assert response.status_code == 400 and response.json()["code"] == "invalid_request", params
    assert (await scene.api.get("/api/v1/alerts", headers=await _key(owner, ["events:write"]))).status_code == 403


async def test_alert_card_shows_recipient_names_and_timeline_pages(scene: Scene, owner: asyncpg.Connection) -> None:
    _ladder, alert_id = await _ladder_alert(owner, scene.engine)
    reader = await _key(owner, ["alerts:read"])
    card = await scene.api.get(f"/api/v1/alerts/{alert_id}", headers=reader)
    assert card.status_code == 200, card.text
    assert [item["employee_name"] for item in card.json()["assignments"]] == ["Сотрудник"]

    url = f"/api/v1/alerts/{alert_id}/timeline"
    whole = await scene.api.get(url, params={"limit": "200"}, headers=reader)
    assert whole.json()["items"][0]["event"] == "created" and whole.json()["next_cursor"] is None
    assert await _all_pages(scene.api, url, reader) == [item["id"] for item in whole.json()["items"]]
    missing = uuid4()
    for path in (f"/api/v1/alerts/{missing}", f"/api/v1/alerts/{missing}/timeline"):
        assert (await scene.api.get(path, headers=reader)).status_code == 404


async def test_employee_alerts_respect_identity_system(scene: Scene, owner: asyncpg.Connection) -> None:
    ladder, alert_id = await _ladder_alert(owner, scene.engine)
    driver = await owner.fetchval(
        "SELECT employee_id FROM trip_responsibles WHERE trip_id = $1 AND role = 'driver'", ladder.trip_id
    )
    external_id = f"to-{uuid4().hex[:8]}"
    await owner.execute("INSERT INTO external_identities (employee_id, system, external_id) "
                        "VALUES ($1, 'truckoffice', $2)", driver, external_id)  # fmt: skip
    url = f"/api/v1/employees/{external_id}/alerts"
    own = await scene.api.get(url, params={"system": "truckoffice"},
                              headers=await _key(owner, ["alerts:read"], "truckoffice"))  # fmt: skip
    assert [item["id"] for item in own.json()["items"]] == [str(alert_id)]
    foreign = await _key(owner, ["alerts:read"], "tms")
    stranger = await scene.api.get(url, params={"system": "truckoffice"}, headers=foreign)
    assert stranger.status_code == 403
    everyone = await _key(owner, ["alerts:read", "alerts:read:all"], "tms")
    assert (await scene.api.get(url, params={"system": "truckoffice"}, headers=everyone)).status_code == 200
    unknown = await scene.api.get("/api/v1/employees/nobody/alerts", params={"system": "tms"}, headers=everyone)
    assert unknown.status_code == 404


async def test_resend_schedules_sending_and_writes_audit(
    scene: Scene, owner: asyncpg.Connection, app: asyncpg.Connection
) -> None:
    _ladder, alert_id = await _ladder_alert(owner, scene.engine)
    assignment_id = await app.fetchval("SELECT id FROM alert_assignments WHERE alert_id = $1", alert_id)
    # Первая отправка уже ушла: иначе повтор совпадёт с ней по dedup_key и новой задачи не будет.
    await owner.execute("UPDATE scheduled_jobs SET status = 'done' WHERE arguments->>'assignment_id' = $1",
                        str(assignment_id))  # fmt: skip
    ops = await _key(owner, ["ops:manage"])
    url = f"/api/v1/alerts/{alert_id}/assignments/{assignment_id}/resend"
    response = await scene.api.post(url, json={"reason": "водитель говорит, что письма нет"}, headers=ops)
    assert response.status_code == 202 and response.json() == {"status": "accepted"}, response.text
    pending = "SELECT count(*) FROM scheduled_jobs WHERE status = 'pending' AND arguments->>'assignment_id' = $1"
    assert await app.fetchval(pending, str(assignment_id)) == 1
    audit = await app.fetchrow("SELECT action, reason FROM audit_log WHERE target_id = $1", str(alert_id))
    assert (audit["action"], audit["reason"]) == ("assignment.resend", "водитель говорит, что письма нет")

    alien = await scene.api.post(f"/api/v1/alerts/{uuid4()}/assignments/{assignment_id}/resend",
                                 json={"reason": "повтор по просьбе"}, headers=ops)  # fmt: skip
    assert alien.status_code == 404
    await scene.api.post(f"/api/v1/alerts/{alert_id}/close", json={"reason": "проверка"},
                         headers=await _key(owner, ["alerts:close"]))  # fmt: skip
    late = await scene.api.post(url, json={"reason": "ещё раз"}, headers=ops)
    assert late.status_code == 409 and late.json()["code"] == "alert_closed"
    assert (
        await scene.api.post(url, json={"reason": "повтор по просьбе"}, headers=await _key(owner, ["alerts:read"]))
    ).status_code == 403


async def _driver_of(owner: asyncpg.Connection, ladder: Ladder) -> str:
    """Привязывает водителю рейса ID в TMS: по нему страница кабинета спрашивает его алерты."""
    external_id = f"tms-{uuid4().hex[:8]}"
    await owner.execute(
        "INSERT INTO external_identities (employee_id, system, external_id) "
        "SELECT employee_id, 'tms', $2 FROM trip_responsibles WHERE trip_id = $1 AND role = 'driver'",
        ladder.trip_id, external_id,
    )  # fmt: skip
    return external_id


async def test_cabinet_shows_own_deadline_buttons_and_counts(scene: Scene, owner: asyncpg.Connection) -> None:
    ladder, alert_id = await _ladder_alert(owner, scene.engine)
    url = f"/api/v1/employees/{await _driver_of(owner, ladder)}/alerts"
    system = {"system": "tms"}
    cabinet = await _key(owner, ["alerts:read:own", "reactions:write"], "tms")
    [item] = (await scene.api.get(url, params=system, headers=cabinet)).json()["items"]
    assert (item["title"], item["mine"]["status"], item["mine"]["overdue"]) == ("Приёмка этапа 4", "pending", False)
    assert item["mine"]["reactions"][0] == "acknowledged" and item["mine"]["opened_at"] is None
    counts = await scene.api.get(f"{url}/summary", params=system, headers=cabinet)
    assert counts.json() == {"open": 1, "waiting": 1, "overdue": 0}

    await owner.execute("UPDATE alert_assignments SET sla_deadline = now() - interval '1 minute' WHERE alert_id = $1",
                        alert_id)  # fmt: skip
    counts = await scene.api.get(f"{url}/summary", params=system, headers=cabinet)
    assert counts.json() == {"open": 1, "waiting": 1, "overdue": 1}
    # Ключ кабинета видит только «мои алерты»: общий список ему закрыт (D-19).
    assert (await scene.api.get("/api/v1/alerts", headers=cabinet)).status_code == 403


async def test_opened_mark_keeps_first_time_and_foreign_alert_is_404(scene: Scene, owner: asyncpg.Connection) -> None:
    ladder, alert_id = await _ladder_alert(owner, scene.engine)
    _other, foreign_id = await _ladder_alert(owner, scene.engine)
    url = f"/api/v1/employees/{await _driver_of(owner, ladder)}/alerts"
    system = {"system": "tms"}
    cabinet = await _key(owner, ["alerts:read:own", "reactions:write"], "tms")
    seen = []
    for _ in range(2):
        marked = await scene.api.post(f"{url}/{alert_id}/opened", params=system, headers=cabinet)
        assert marked.status_code == 200, marked.text
        card = await scene.api.get(f"{url}/{alert_id}", params=system, headers=cabinet)
        seen.append(card.json()["mine"]["opened_at"])
    assert seen[0] is not None and seen[0] == seen[1]
    assert card.json()["mine"]["status"] == "pending"  # открыть — не значит ответить
    assert (await scene.api.get(f"{url}/{foreign_id}", params=system, headers=cabinet)).status_code == 404
    assert (await scene.api.post(f"{url}/{foreign_id}/opened", params=system, headers=cabinet)).status_code == 404

    closer = await _key(owner, ["alerts:close"])
    await scene.api.post(f"/api/v1/alerts/{alert_id}/close", json={"reason": "проверка"}, headers=closer)
    closed = await scene.api.get(f"{url}/{alert_id}", params=system, headers=cabinet)
    assert closed.json()["mine"]["reactions"] == []  # по закрытому алерту кнопок нет
