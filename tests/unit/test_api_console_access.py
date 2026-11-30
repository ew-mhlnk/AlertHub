"""Вход консоли по OIDC в API: подпись, издатель, получатель, срок, роли (AGENTS 1; 4, п. 21; 9.4).

Консоль — обычный клиент /api/v1: роль даёт ровно те операции, что записаны в x-console-roles контракта.
"""

import time

import httpx
import jwt
import pytest

from alert_hub.api.app import create_app
from alert_hub.application.ports.console_tokens import InvalidConsoleTokenError
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.journal.timeline import ActorType
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from helpers.api_guards import memory_guards
from helpers.fakes import FakeProbe
from helpers.notification_stack import NotificationScene
from helpers.oidc_tokens import TestIdp

REACTION = {"employee_ref": {"system": "telegram", "external_id": "tg-anna"}, "reaction": "acknowledged"}


async def _scene(idp: TestIdp | None) -> tuple[NotificationScene, Alert]:
    scene = NotificationScene(guards=memory_guards(None if idp is None else idp.verifier()))
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(Channel.MAIL)
    alert = await scene.open_alert()
    return scene, alert


def _client(scene: NotificationScene) -> httpx.AsyncClient:
    app = create_app(probes=(FakeProbe("database"),), health_timeout_sec=0.5, services=scene.services())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _react(scene: NotificationScene, alert: Alert, token: str) -> httpx.Response:
    async with _client(scene) as client:
        return await client.post(
            f"/api/v1/alerts/{alert.id}/reactions", json=REACTION, headers={"Authorization": f"Bearer {token}"}
        )


async def test_operator_reacts_for_recipient_and_is_recorded_as_user() -> None:
    idp = TestIdp()
    scene, alert = await _scene(idp)
    response = await _react(scene, alert, idp.token("operator"))
    assert response.status_code == 200, response.text
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.ACKNOWLEDGED
    authors = {(entry.event, entry.actor_type, entry.actor_id) for entry in scene.store.rules.timeline}
    assert ("acknowledged", ActorType.USER, "user-1") in authors


@pytest.mark.parametrize("roles", [("viewer",), ("admin",), ("auditor",), ()])
async def test_roles_without_operator_cannot_react(roles: tuple[str, ...]) -> None:
    idp = TestIdp()
    scene, alert = await _scene(idp)
    response = await _react(scene, alert, idp.token(*roles))
    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.PENDING


def _bad_tokens(idp: TestIdp) -> dict[str, str]:
    expired = int(time.time()) - 3600
    unsigned = jwt.encode({"iss": "x", "aud": "y", "sub": "z", "exp": expired}, key=None, algorithm="none")
    forged = jwt.encode({"sub": "user-1", "roles": ["operator"]}, "secret", "HS256", {"kid": "key-1"})
    return {
        "expired": idp.token("operator", exp=expired),
        "foreign_audience": idp.token("operator", aud="other-app"),
        "foreign_issuer": idp.token("operator", iss="https://evil.example.test"),
        "unknown_key": idp.token("operator", kid="key-from-nowhere"),
        "signed_by_other_key": TestIdp().token("operator"),
        "alg_none": unsigned,
        "hs256_with_public_kid": forged,
        "garbage": "not-a-jwt",
    }


async def test_invalid_tokens_are_rejected_with_401() -> None:
    idp = TestIdp()
    scene, alert = await _scene(idp)
    for name, token in _bad_tokens(idp).items():
        response = await _react(scene, alert, token)
        assert (name, response.status_code, response.json()["code"]) == (name, 401, "unauthorized")
        assert "Bearer" in response.headers["WWW-Authenticate"]
    assert scene.assignments(alert.id)[0].status is AssignmentStatus.PENDING


async def test_console_login_disabled_without_oidc_settings() -> None:
    scene, alert = await _scene(None)
    response = await _react(scene, alert, TestIdp().token("operator"))
    assert response.status_code == 401


async def test_unknown_kid_does_not_hammer_identity_provider() -> None:
    # Поддельные токены с выдуманным kid не должны заставлять API ходить в IdP на каждый запрос (jwks_cache).
    idp = TestIdp()
    verifier = idp.verifier(refresh_min_interval_sec=60)
    for _ in range(5):
        with pytest.raises(InvalidConsoleTokenError):
            await verifier.verify(idp.token("operator", kid="unknown"))
    assert idp.jwks_requests == 1
    user = await verifier.verify(idp.token("operator", "auditor", "superuser"))
    assert {role.value for role in user.roles} == {"operator", "auditor"}
    assert idp.jwks_requests == 1


async def test_api_key_still_works_next_to_console_login() -> None:
    idp = TestIdp()
    scene, alert = await _scene(idp)
    key = scene.api_client("bot", "reactions:write", system=IdentitySystem.TELEGRAM)
    async with _client(scene) as client:
        response = await client.post(f"/api/v1/alerts/{alert.id}/reactions", json=REACTION,
                                          headers={"X-Api-Key": key})  # fmt: skip
    assert response.status_code == 200
