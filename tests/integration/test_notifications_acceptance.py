"""Приёмка этапа 3 (ТЗ 9) на настоящей БД и SMTP-заглушке: алерт с тремя обязательными получателями
не закрывается, пока не отреагируют все трое; реакция по ссылке срабатывает ровно один раз.

Письма уходят через scheduled_jobs и тот же сборщик обработчиков, что и в воркере; реакции — через HTTP API.
"""

import re
from collections.abc import AsyncIterator
from datetime import timedelta
from uuid import uuid4

import asyncpg
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.channels.mail import MailChannel
from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.notification_parameters import SqlNotificationParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import create_app
from alert_hub.api.services import ApiPorts, MessengerSecrets, build_api_services
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.config_channels import MailSettings
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.models.enums import Channel
from alert_hub.workers.notification_wiring import NotificationParts, build_notification_handlers
from channels_mock.inbox import INBOX
from channels_mock.smtp_server import start_smtp_server
from helpers.api_guards import sql_guards
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import TEST_SECURITY

URL_BASE = "http://console.test/r/"
LINK = re.compile(re.escape(URL_BASE) + r"([A-Za-z0-9_-]+)")


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    built = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield built
    await built.dispose()


@pytest.fixture
async def smtp_port() -> AsyncIterator[int]:
    INBOX.clear("mail")
    server = await start_smtp_server("127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    INBOX.clear("mail")


async def _three_recipients(owner: asyncpg.Connection) -> tuple[str, list[str]]:
    """Тип с политикой all_required и тремя обязательными получателями роли security (почта)."""
    code, emails = f"ACC-{uuid4().hex[:6]}", [f"{name}-{uuid4().hex[:6]}@example.test" for name in "abc"]
    await owner.execute(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings) "
        "VALUES ($1, 'Приёмка этапа 3', 'high', 0, 0, 'all_required', false, 'escalate_normally', "
        "'{type_code}:unit:{unit_id}', 0, '{}')",
        code,
    )
    await owner.execute(
        "INSERT INTO recipient_rules (alert_type_code, level, role, sla_sec, reaction_required, channels) "
        "VALUES ($1, 0, 'security', 900, true, ARRAY['mail'])",
        code,
    )
    await owner.execute("DELETE FROM role_assignments WHERE role = 'security'")
    for email in emails:
        employee_id = await owner.fetchval(
            "INSERT INTO employees (tabn_hash, full_name, email) VALUES ($1, 'Сотрудник', $2) RETURNING id",
            f"hash-{uuid4().hex}", email,
        )  # fmt: skip
        await owner.execute("INSERT INTO role_assignments (role, employee_id) VALUES ('security', $1)", employee_id)
    return code, emails


async def _open_alert(engine: AsyncEngine, code: str) -> object:
    clock = SystemClock()
    async with SqlIngestionUnitOfWork(engine, "test", timedelta(minutes=1)) as store:
        alert_type = await store.alert_types.get(code)
        assert alert_type is not None
        new_alert = NewAlert(alert_type, f"{code}:unit:U-ACC", clock.now(), await store.alert_types.revision(),
                             unit_id=None)  # fmt: skip
        alert = await OpenAlert(clock, AssignRecipients(clock), RecordAlertEvent(clock)).execute(store, new_alert, ())
        await store.commit()
    return alert.id


async def _send_mail(engine: AsyncEngine, smtp_port: int, tokens: HmacTokenHasher) -> None:
    def unit_of_work() -> SqlIngestionUnitOfWork:
        return SqlIngestionUnitOfWork(engine, "test-notifier", timedelta(minutes=1))

    mail = MailChannel(MailSettings("127.0.0.1", smtp_port, "alerthub@test"), timeout_sec=5)
    parts = NotificationParts(unit_of_work, {Channel.MAIL: mail}, SqlNotificationParameters(engine, 0.0), tokens,
                              SystemClock(), URL_BASE)  # fmt: skip
    runner = RunDueJobs(unit_of_work, build_notification_handlers(parts), SystemClock(), {"channel": "mail"})
    assert await runner.execute(50) >= 3


def _api(engine: AsyncEngine, tokens: HmacTokenHasher) -> httpx.AsyncClient:
    unit_of_work = lambda: SqlIngestionUnitOfWork(engine, "test-api", timedelta(minutes=1))  # noqa: E731
    ports = ApiPorts(
        unit_of_work, SqlApiClients(engine), tokens, SystemClock(), unit_of_work, SqlAlertQueries(engine), unit_of_work
    )
    app = create_app(
        probes=(),
        health_timeout_sec=1,
        services=build_api_services(ports, MessengerSecrets(None, None), sql_guards(engine)),
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _react(api: httpx.AsyncClient, token: str, reaction: str) -> httpx.Response:
    return await api.post(f"/api/v1/reaction-links/{token}/reactions", json={"reaction": reaction})


def _first_links(emails: list[str]) -> list[str]:
    """Токены из писем: по одному на каждого получателя."""
    letters = {letter["to"][0]: letter for letter in INBOX.messages["mail"] if letter["to"][0] in emails}  # type: ignore[index]
    assert sorted(letters) == sorted(emails)
    found = [LINK.search(str(letters[email]["text"])) for email in emails]
    tokens = [match.group(1) for match in found if match is not None]
    assert len(tokens) == 3
    return tokens


async def _react_all(api: httpx.AsyncClient, app: asyncpg.Connection, alert_id: object, tokens: list[str]) -> list[str]:
    """Каждый принимает алерт по ссылке, затем решает его по ссылке следующего шага; возвращает вторые токены."""
    for token in tokens:  # открытие ссылки (GET) токен не тратит
        assert (await api.get(f"/api/v1/reaction-links/{token}")).status_code == 200
    next_tokens = []
    for token in tokens:
        accepted = await _react(api, token, "acknowledged")
        assert accepted.status_code == 200, accepted.text
        next_tokens.append(accepted.json()["next_token"])
        reused = await _react(api, token, "resolved")
        assert (reused.status_code, reused.json()["code"]) == (410, "link_gone")
    for done, token in enumerate(next_tokens, start=1):
        resolved = await _react(api, token, "resolved")
        assert resolved.status_code == 200, resolved.text
        status = await app.fetchval("SELECT status FROM alerts WHERE id = $1", alert_id)
        assert status == ("resolved" if done == len(tokens) else "acknowledged"), f"после {done} из 3 решений"
    assert (await _react(api, next_tokens[0], "resolved")).status_code == 410
    return next_tokens


async def _assert_journals(app: asyncpg.Connection, alert_id: object, tokens: list[str]) -> None:
    """Журнал алерта, журнал доставки с маскированными адресами и ссылки только в виде хэшей."""
    alert = await app.fetchrow("SELECT status, resolution FROM alerts WHERE id = $1", alert_id)
    assert (alert["status"], alert["resolution"]) == ("resolved", "policy")
    events = await app.fetch("SELECT event FROM alert_timeline WHERE alert_id = $1 ORDER BY recorded_at", alert_id)
    names = [row["event"] for row in events]
    assert names[:2] == ["created", "notified"] and names[-1] == "resolved_by_policy"
    assert names.count("reaction") == 6
    deliveries = await app.fetch(
        "SELECT d.status, d.address_masked FROM deliveries d JOIN alert_assignments a ON a.id = d.assignment_id "
        "WHERE a.alert_id = $1",
        alert_id,
    )
    assert [row["status"] for row in deliveries] == ["delivered"] * 3
    assert all("***@example.test" in row["address_masked"] for row in deliveries)
    stored = await app.fetch(
        "SELECT l.token_hash FROM reaction_links l JOIN alert_assignments a ON a.id = l.assignment_id "
        "WHERE a.alert_id = $1",
        alert_id,
    )
    assert len(stored) == 6 and not {row["token_hash"] for row in stored} & set(tokens)


async def test_three_required_recipients_close_alert_only_together_and_links_work_once(
    engine: AsyncEngine, smtp_port: int, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    code, emails = await _three_recipients(owner)
    alert_id = await _open_alert(engine, code)
    tokens = HmacTokenHasher(TEST_SECURITY.hash_key)
    await _send_mail(engine, smtp_port, tokens)
    first_tokens = _first_links(emails)
    assert await app.fetchval("SELECT status FROM alerts WHERE id = $1", alert_id) == "notified"
    async with _api(engine, tokens) as api:
        next_tokens = await _react_all(api, app, alert_id, first_tokens)
    await _assert_journals(app, alert_id, first_tokens + next_tokens)


async def _truckoffice_client(owner: asyncpg.Connection, email: str, tokens: HmacTokenHasher) -> tuple[str, str]:
    """ID сотрудника в TruckOffice и ключ клиента API TruckOffice (в БД — только хэш ключа)."""
    employee_id = await owner.fetchval("SELECT id FROM employees WHERE email = $1", email)
    driver_id = f"D-{uuid4().hex[:8]}"
    await owner.execute(
        "INSERT INTO external_identities (employee_id, system, external_id) VALUES ($1, 'truckoffice', $2)",
        employee_id,
        driver_id,
    )
    api_key = f"to-key-{uuid4().hex}"
    await owner.execute(
        "INSERT INTO api_clients (name, key_hash, scopes, identity_system) "
        "VALUES ('truckoffice', $1, ARRAY['reactions:write'], 'truckoffice')",
        tokens.hash(api_key),
    )
    return driver_id, api_key


async def test_rest_reaction_with_real_api_key_and_identity_check(
    engine: AsyncEngine, smtp_port: int, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    """Ключ хранится только HMAC-хэшем; клиент TruckOffice реагирует только за своих сотрудников (п. 21)."""
    code, emails = await _three_recipients(owner)
    tokens = HmacTokenHasher(TEST_SECURITY.hash_key)
    driver_id, api_key = await _truckoffice_client(owner, emails[0], tokens)
    alert_id = await _open_alert(engine, code)
    url = f"/api/v1/alerts/{alert_id}/reactions"
    own = {"employee_ref": {"system": "truckoffice", "external_id": driver_id}, "reaction": "acknowledged"}
    foreign = {"employee_ref": {"system": "telegram", "external_id": "42"}, "reaction": "acknowledged"}
    async with _api(engine, tokens) as api:
        wrong_key = await api.post(url, json=own, headers={"X-Api-Key": "not-a-key"})
        mismatch = await api.post(url, json=foreign, headers={"X-Api-Key": api_key})
        accepted = await api.post(url, json=own, headers={"X-Api-Key": api_key})
    assert wrong_key.status_code == 401 and mismatch.status_code == 403
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["alert_status"] == "acknowledged"
    actor = await app.fetchval(
        "SELECT actor_type FROM alert_timeline WHERE alert_id = $1 AND event = 'reaction'", alert_id
    )
    assert actor == "api_client"
    assert await app.fetchval("SELECT count(*) FROM api_clients WHERE key_hash = $1", api_key) == 0
