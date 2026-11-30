"""Idempotency-Key и лимит частоты в HTTP-слое (ТЗ 7.2; NFR-2; AGENTS 4, п. 25).

Хранилище ключей здесь в памяти с теми же правилами; SQL-реализацию проверяет интеграционный тест.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import Depends

from alert_hub.api.app import create_app
from alert_hub.api.auth import require_access
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.idempotency import ClaimOutcome, ClaimTiming, IdempotencyClaim, StoredResponse
from alert_hub.application.use_cases.finish_idempotent_request import FinishIdempotentRequest
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from helpers.api_guards import CounterInMemory, IdempotencyInMemory, memory_guards
from helpers.contracts import load_openapi
from helpers.fakes import FakeProbe
from helpers.notification_stack import NotificationScene

ACK = {"employee_ref": {"system": "telegram", "external_id": "tg-anna"}, "reaction": "acknowledged"}
IN_PROGRESS = {"employee_ref": {"system": "telegram", "external_id": "tg-anna"}, "reaction": "in_progress"}
STRANGER = {"employee_ref": {"system": "telegram", "external_id": "tg-nobody"}, "reaction": "acknowledged"}
"""Чужой сотрудник: обработчик всегда отвечает 403, поэтому видно, что 429 дал именно лимит."""


async def _scene(rate_limit: int = 1000) -> tuple[NotificationScene, Alert, str]:
    scene = NotificationScene(guards=memory_guards(rate_limit=rate_limit))
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(Channel.MAIL)
    alert = await scene.open_alert()
    key = scene.api_client("bot", "reactions:write", system=IdentitySystem.TELEGRAM)
    return scene, alert, key


def _client(scene: NotificationScene) -> httpx.AsyncClient:
    app = create_app(probes=(FakeProbe("database"),), health_timeout_sec=0.5, services=scene.services())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _headers(api_key: str, idempotency_key: str | None = None) -> dict[str, str]:
    headers = {"X-Api-Key": api_key}
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return headers


async def test_repeat_with_same_key_returns_first_response_and_changes_nothing() -> None:
    scene, alert, api_key = await _scene()
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        first = await client.post(url, json=ACK, headers=_headers(api_key, "reaction-0001"))
        events_after_first = scene.events(alert.id)
        repeat = await client.post(url, json=ACK, headers=_headers(api_key, "reaction-0001"))
    assert first.status_code == repeat.status_code == 200
    assert repeat.json() == first.json()
    assert repeat.headers["Idempotent-Replayed"] == "true" and "Idempotent-Replayed" not in first.headers
    assert scene.events(alert.id) == events_after_first


async def test_same_key_with_other_body_is_422_and_not_applied() -> None:
    scene, alert, api_key = await _scene()
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        await client.post(url, json=ACK, headers=_headers(api_key, "reaction-0002"))
        reused = await client.post(url, json=IN_PROGRESS, headers=_headers(api_key, "reaction-0002"))
    assert (reused.status_code, reused.json()["code"]) == (422, "idempotency_key_reused")
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.ACKNOWLEDGED


async def test_error_responses_are_replayed_too() -> None:
    # 4xx запоминается: повтор того же запроса даст тот же ответ, без второго выполнения.
    scene, alert, api_key = await _scene()
    url = f"/api/v1/alerts/{alert.id}/reactions"
    stranger = {"employee_ref": {"system": "telegram", "external_id": "tg-nobody"}, "reaction": "acknowledged"}
    async with _client(scene) as client:
        first = await client.post(url, json=stranger, headers=_headers(api_key, "reaction-0003"))
        repeat = await client.post(url, json=stranger, headers=_headers(api_key, "reaction-0003"))
    assert first.status_code == repeat.status_code == 403
    assert repeat.json()["code"] == "not_recipient" and repeat.headers["Idempotent-Replayed"] == "true"


async def test_key_in_progress_gives_409_and_bad_key_gives_400() -> None:
    scene, alert, api_key = await _scene()
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        short = await client.post(url, json=ACK, headers=_headers(api_key, "short"))
        # Заявка без ответа — как будто первый такой запрос ещё выполняется в другой реплике.
        store = scene.guards.idempotency
        assert isinstance(store, IdempotencyInMemory)
        first = await client.post(url, json=ACK, headers=_headers(api_key, "reaction-0004"))
        [entry] = [entry for (_owner, key), entry in store.entries.items() if key == "reaction-0004"]
        entry.response = None
        busy = await client.post(url, json=ACK, headers=_headers(api_key, "reaction-0004"))
    assert (short.status_code, short.json()["code"]) == (400, "invalid_request")
    assert first.status_code == 200
    assert (busy.status_code, busy.json()["code"]) == (409, "request_in_progress")


async def test_keys_of_different_clients_do_not_collide() -> None:
    scene, alert, api_key = await _scene()
    other_key = scene.api_client("other-bot", "reactions:write", system=IdentitySystem.TELEGRAM)
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        first = await client.post(url, json=ACK, headers=_headers(api_key, "shared-key-01"))
        other = await client.post(url, json=IN_PROGRESS, headers=_headers(other_key, "shared-key-01"))
    assert first.status_code == other.status_code == 200
    assert other.json()["assignment_status"] == "in_progress"


async def test_server_failure_releases_key_for_retry() -> None:
    store = IdempotencyInMemory()
    claim = IdempotencyClaim("api_client:x", "key-00000001", "hash")
    now = datetime(2026, 11, 30, tzinfo=UTC)
    timing = ClaimTiming(now, timedelta(hours=24), timedelta(minutes=2))
    assert (await store.claim(claim, timing)).outcome is ClaimOutcome.CLAIMED
    await FinishIdempotentRequest(store).execute(claim.owner, claim.key, StoredResponse(503, {"code": "x"}))
    assert (await store.claim(claim, timing)).outcome is ClaimOutcome.CLAIMED
    await FinishIdempotentRequest(store).execute(claim.owner, claim.key, None)
    assert (await store.claim(claim, timing)).outcome is ClaimOutcome.CLAIMED


async def test_rate_limit_gives_429_with_retry_after_per_caller() -> None:
    scene, alert, api_key = await _scene(rate_limit=2)
    other_key = scene.api_client("other-bot", "reactions:write", system=IdentitySystem.TELEGRAM)
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        codes = [(await client.post(url, json=STRANGER, headers=_headers(api_key))).status_code for _ in range(2)]
        limited = await client.post(url, json=STRANGER, headers=_headers(api_key))
        other = await client.post(url, json=STRANGER, headers=_headers(other_key))
    assert codes == [403, 403]
    assert (limited.status_code, limited.json()["code"], limited.headers["Retry-After"]) == (429, "rate_limited", "42")
    assert other.status_code == 403
    schema = load_openapi()["components"]["responses"]["TooManyRequests"]
    assert "Retry-After" in schema["headers"]


async def test_rate_limit_is_skipped_when_counter_is_down() -> None:
    # Redis — только кэш: его потеря не останавливает API (AGENTS 4, п. 25).
    scene, alert, api_key = await _scene(rate_limit=1)
    counter = scene.guards.request_counter
    assert isinstance(counter, CounterInMemory)
    counter.unavailable = True
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        codes = [(await client.post(url, json=STRANGER, headers=_headers(api_key))).status_code for _ in range(3)]
    assert codes == [403, 403, 403]


async def test_crashed_handler_releases_key_so_client_can_retry() -> None:
    scene, _alert, api_key = await _scene()
    app = create_app(probes=(FakeProbe("database"),), health_timeout_sec=0.5, services=scene.services())

    @app.post("/api/v1/test-crash")
    async def crash(_caller: Annotated[Caller, Depends(require_access("postAlertReaction"))]) -> None:
        raise RuntimeError("сбой обработчика")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/v1/test-crash", json={}, headers=_headers(api_key, "crash-key-01"))
    store = scene.guards.idempotency
    assert isinstance(store, IdempotencyInMemory)
    assert response.status_code == 500
    assert store.entries == {}
