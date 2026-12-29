"""Idempotency-Key у реакции по ссылке: потерянный ответ не лишает следующего шага (ТЗ 7.2; NFR-2; FR-34).

Регрессия: повтор успешного POST отвечал 410 link_gone, и пользователь не получал next_token.
"""

import httpx

from alert_hub.api.app import create_app
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, RecipientRole
from helpers.api_guards import IdempotencyInMemory
from helpers.fakes import FakeProbe
from helpers.notification_stack import NotificationScene

ACK, REJECT = {"reaction": "acknowledged"}, {"reaction": "rejected"}
KEY = {"Idempotency-Key": "link-key-0001"}


async def _scene() -> tuple[NotificationScene, Alert, str]:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(Channel.MAIL)
    alert = await scene.open_alert()
    await scene.run_channel(Channel.MAIL)
    [token] = scene.tokens.issued
    return scene, alert, f"/api/v1/reaction-links/{token}/reactions"


def _client(scene: NotificationScene) -> httpx.AsyncClient:
    app = create_app(probes=(FakeProbe("database"),), health_timeout_sec=0.5, services=scene.services())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _entries(scene: NotificationScene) -> dict[tuple[str, str], object]:
    store = scene.guards.idempotency
    assert isinstance(store, IdempotencyInMemory)
    return dict(store.entries)


async def test_repeat_returns_first_response_with_next_token() -> None:
    scene, alert, url = await _scene()
    async with _client(scene) as client:
        first = await client.post(url, json=ACK, headers=KEY)
        events = scene.events(alert.id)
        repeat = await client.post(url, json=ACK, headers=KEY)
        next_step = await client.get(f"/api/v1/reaction-links/{repeat.json()['next_token']}")
    assert first.status_code == repeat.status_code == 200
    assert repeat.json() == first.json() and repeat.json()["next_token"]
    assert repeat.headers["Idempotent-Replayed"] == "true"
    assert first.headers["Cache-Control"] == repeat.headers["Cache-Control"] == "no-store"
    assert scene.events(alert.id) == events
    assert next_step.status_code == 200


async def test_other_key_or_no_key_does_not_reuse_spent_link() -> None:
    # Ссылка остаётся одноразовой: первый ответ получает только тот, кто знает ключ первого запроса.
    scene, _alert, url = await _scene()
    async with _client(scene) as client:
        await client.post(url, json=ACK, headers=KEY)
        other = await client.post(url, json=ACK, headers={"Idempotency-Key": "link-key-0002"})
        bare = await client.post(url, json=ACK)
    assert (other.status_code, other.json()["code"]) == (410, "link_gone")
    assert (bare.status_code, bare.json()["code"]) == (410, "link_gone")


async def test_same_key_with_other_reaction_is_422() -> None:
    scene, alert, url = await _scene()
    async with _client(scene) as client:
        await client.post(url, json=ACK, headers=KEY)
        reused = await client.post(url, json=REJECT, headers=KEY)
    assert (reused.status_code, reused.json()["code"]) == (422, "idempotency_key_reused")
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.ACKNOWLEDGED


async def test_key_belongs_to_link_and_token_is_not_stored() -> None:
    scene, _alert, url = await _scene()
    async with _client(scene) as client:
        await client.post(url, json=ACK, headers=KEY)
    [(owner, _key)] = _entries(scene)
    assert owner == f"reaction_link:{scene.tokens.hash(scene.tokens.issued[0])}"


async def test_unknown_link_is_404_and_leaves_no_key() -> None:
    scene, _alert, _url = await _scene()
    async with _client(scene) as client:
        response = await client.post(f"/api/v1/reaction-links/{'A' * 43}/reactions", json=ACK, headers=KEY)
    assert response.status_code == 404
    assert _entries(scene) == {}
