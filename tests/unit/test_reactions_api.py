"""HTTP-слой реакций: ключи и scope, формат ошибок, ссылки, кнопки Telegram/Viber, ручное закрытие.

Ответы сверяются со схемами contracts/openapi.yaml (ТЗ 7.1–7.3; FR-31…FR-35; AGENTS 4, пп. 10, 17, 21).
"""

import hashlib
import hmac
import json
from typing import Any
from uuid import uuid4

import httpx
from fastapi.routing import APIRoute
from jsonschema import Draft202012Validator

from alert_hub.adapters.channels.reaction_buttons import button_data
from alert_hub.api.app import create_app
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, Reaction
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from helpers.contracts import load_openapi
from helpers.fakes import FakeProbe
from helpers.notification_stack import NotificationScene

TELEGRAM_SECRET, VIBER_TOKEN = "tg-secret", "viber-token"


def _validate(schema_name: str, body: object) -> None:
    openapi = load_openapi()
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": openapi["components"]}
    Draft202012Validator(schema).validate(body)


def _client(scene: NotificationScene) -> httpx.AsyncClient:
    app = create_app(probes=(FakeProbe("database"),), health_timeout_sec=0.5, services=scene.services())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _scene() -> tuple[NotificationScene, Alert]:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg", viber="vb")
    scene.rule(Channel.MAIL)
    alert = await scene.open_alert()
    await scene.run_channel(Channel.MAIL)
    return scene, alert


def _reaction_body(external_id: str = "tg-anna", reaction: str = "acknowledged", **extra: object) -> dict[str, Any]:
    return {"employee_ref": {"system": "telegram", "external_id": external_id}, "reaction": reaction, **extra}


def test_every_implemented_route_is_in_contract() -> None:
    app = create_app(probes=(), health_timeout_sec=0.5, services=NotificationScene().services())
    paths = load_openapi()["paths"]
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        for method in route.methods:
            operation = paths[route.path][method.lower()]
            assert operation["operationId"] == route.operation_id, route.path


async def test_reaction_requires_key_and_scope() -> None:
    scene, alert = await _scene()
    reader = scene.api_client("reader", "alerts:read", system=IdentitySystem.TELEGRAM)
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        anonymous = await client.post(url, json=_reaction_body())
        unknown = await client.post(url, json=_reaction_body(), headers={"X-Api-Key": "key-nobody"})
        no_scope = await client.post(url, json=_reaction_body(), headers={"X-Api-Key": reader})
    assert (anonymous.status_code, unknown.status_code, no_scope.status_code) == (401, 401, 403)
    for response in (anonymous, unknown, no_scope):
        _validate("Error", response.json())
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.PENDING


async def test_reaction_by_api_client_of_same_identity_system() -> None:
    scene, alert = await _scene()
    bot = scene.api_client("bot", "reactions:write", system=IdentitySystem.TELEGRAM)
    url = f"/api/v1/alerts/{alert.id}/reactions"
    async with _client(scene) as client:
        typo = await client.post(url, json=_reaction_body(extra_field=1), headers={"X-Api-Key": bot})
        stranger = await client.post(url, json=_reaction_body("tg-nobody"), headers={"X-Api-Key": bot})
        foreign = {"employee_ref": {"system": "viber", "external_id": "vb-anna"}, "reaction": "acknowledged"}
        mismatch = await client.post(url, json=foreign, headers={"X-Api-Key": bot})
        accepted = await client.post(url, json=_reaction_body(), headers={"X-Api-Key": bot})
        missing = await client.post(f"/api/v1/alerts/{uuid4()}/reactions", json=_reaction_body(),
                                    headers={"X-Api-Key": bot})  # fmt: skip
    assert (typo.status_code, typo.json()["code"]) == (400, "invalid_request")
    assert (stranger.status_code, stranger.json()["code"]) == (403, "not_recipient")
    assert (mismatch.status_code, mismatch.json()["code"]) == (403, "identity_system_mismatch")
    assert accepted.status_code == 200 and accepted.json()["alert_status"] == "acknowledged"
    _validate("ReactionResult", accepted.json())
    assert missing.status_code == 404
    _validate("Error", missing.json())


async def test_link_page_shows_card_and_accepts_reaction_once() -> None:
    scene, alert = await _scene()
    [token] = scene.tokens.issued
    url = f"/api/v1/reaction-links/{token}"
    async with _client(scene) as client:
        card = await client.get(url)
        again = await client.get(url)
        reacted = await client.post(f"{url}/reactions", json={"reaction": "acknowledged"})
        reused = await client.post(f"{url}/reactions", json={"reaction": "resolved"})
        forged = await client.get("/api/v1/reaction-links/" + "A" * 43)
    assert card.status_code == again.status_code == 200
    assert card.headers["Cache-Control"] == "no-store"
    _validate("ReactionLinkCard", card.json())
    assert card.json()["alert_type_code"] == alert.type_code
    assert reacted.status_code == 200
    _validate("ReactionLinkResult", reacted.json())
    assert reacted.json()["next_token"] not in (None, token)
    assert (reused.status_code, reused.json()["code"]) == (410, "link_gone")
    assert forged.status_code == 404


async def test_link_next_step_resolves_alert() -> None:
    scene, alert = await _scene()
    [token] = scene.tokens.issued
    async with _client(scene) as client:
        first = await client.post(f"/api/v1/reaction-links/{token}/reactions", json={"reaction": "acknowledged"})
        next_token = first.json()["next_token"]
        card = await client.get(f"/api/v1/reaction-links/{next_token}")
        done = await client.post(f"/api/v1/reaction-links/{next_token}/reactions", json={"reaction": "resolved"})
    assert "resolved" in card.json()["allowed_reactions"]
    assert done.json()["alert_status"] == "resolved" and done.json()["next_token"] is None
    assert scene.alert(alert.id).status is AlertStatus.RESOLVED


def _telegram_press(sender: str, data: str) -> dict[str, Any]:
    return {"update_id": 1, "callback_query": {"id": "cb-1", "from": {"id": sender}, "data": data}}


async def test_telegram_button_checks_secret_and_presser() -> None:
    scene, alert = await _scene()
    assignment_id = scene.assignments(alert.id)[0].id
    data = button_data(Reaction.ACKNOWLEDGED, assignment_id)
    url = "/api/v1/integrations/telegram/updates"
    headers = {"X-Telegram-Bot-Api-Secret-Token": TELEGRAM_SECRET}
    async with _client(scene) as client:
        forged = await client.post(
            url, json=_telegram_press("tg-anna", data), headers={"X-Telegram-Bot-Api-Secret-Token": "x"}
        )
        foreign = await client.post(url, json=_telegram_press("tg-boris", data), headers=headers)
        other = await client.post(url, json={"update_id": 2, "message": {"text": "привет"}}, headers=headers)
        junk = await client.post(url, json=_telegram_press("tg-anna", "something"), headers=headers)
        own = await client.post(url, json=_telegram_press("tg-anna", data), headers=headers)
    assert forged.status_code == 401
    assert foreign.json()["text"] == "Эта кнопка не для вас"
    assert other.json() == {} and junk.json() == {}
    assert own.json() == {"method": "answerCallbackQuery", "callback_query_id": "cb-1", "text": "Принято, спасибо"}
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.ACKNOWLEDGED


def _signed(event: dict[str, Any], token: str = VIBER_TOKEN) -> tuple[bytes, dict[str, str]]:
    body = json.dumps(event).encode()
    signature = hmac.new(token.encode(), body, hashlib.sha256).hexdigest()
    return body, {"X-Viber-Content-Signature": signature, "Content-Type": "application/json"}


async def test_viber_button_requires_valid_signature() -> None:
    scene, alert = await _scene()
    data = button_data(Reaction.REJECTED, scene.assignments(alert.id)[0].id)
    event = {"event": "message", "sender": {"id": "vb-anna"}, "message": {"type": "text", "text": data}}
    url = "/api/v1/integrations/viber/callback"
    async with _client(scene) as client:
        body, bad_headers = _signed(event, "wrong-token")
        forged = await client.post(url, content=body, headers=bad_headers)
        service = await client.post(
            url, content=_signed({"event": "webhook"})[0], headers=_signed({"event": "webhook"})[1]
        )
        body, headers = _signed(event)
        pressed = await client.post(url, content=body, headers=headers)
    assert forged.status_code == 401 and service.status_code == 200
    assert pressed.status_code == 200
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.REJECTED


async def test_disabled_messenger_integration_rejects_calls() -> None:
    scene, _ = await _scene()
    app = create_app(probes=(), health_timeout_sec=0.5, services=scene.services(telegram=None, viber=None))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        telegram = await client.post("/api/v1/integrations/telegram/updates", json={},
                                     headers={"X-Telegram-Bot-Api-Secret-Token": "anything"})  # fmt: skip
        body, headers = _signed({"event": "webhook"})
        viber = await client.post("/api/v1/integrations/viber/callback", content=body, headers=headers)
    assert telegram.status_code == viber.status_code == 401


async def test_manual_close_needs_scope_and_reason() -> None:
    scene, alert = await _scene()
    operator = scene.api_client("ops", "alerts:close")
    url = f"/api/v1/alerts/{alert.id}/close"
    async with _client(scene) as client:
        short = await client.post(url, json={"reason": "x"}, headers={"X-Api-Key": operator})
        closed = await client.post(url, json={"reason": "ложное срабатывание"}, headers={"X-Api-Key": operator})
        twice = await client.post(url, json={"reason": "ещё раз"}, headers={"X-Api-Key": operator})
    assert short.status_code == 400
    assert closed.status_code == 200
    _validate("AlertDetails", closed.json())
    assert (closed.json()["status"], closed.json()["resolution"]) == ("resolved", "manual")
    assert (twice.status_code, twice.json()["code"]) == (409, "alert_closed")
    [audit] = scene.notifications.audit
    assert audit.actor.id == str(next(iter(scene.api_clients.values())).id)
