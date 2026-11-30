"""Журналы только для добавления — на уровне прав БД и триггера, а не только кода (AGENTS 3, п. 12; 4, п. 31)."""

import uuid

import asyncpg
import pytest

from alert_hub.adapters.db.migration_sql import JOURNAL_TABLES


async def _create_alert(owner: asyncpg.Connection) -> uuid.UUID:
    await owner.execute(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, dedup_template) "
        "VALUES ('TEST-1', 'Тест', 'low', 0, 0, 'any', false, '{type_code}:unit:{unit_id}') ON CONFLICT DO NOTHING"
    )
    alert_id: uuid.UUID = await owner.fetchval(
        "INSERT INTO alerts (type_code, dedup_key, severity, status, triggered_at, directory_revision) "
        "VALUES ('TEST-1', $1, 'low', 'created', now(), 0) RETURNING id",
        f"TEST-1:{uuid.uuid4()}",
    )
    return alert_id


async def test_app_can_append_and_read_timeline(owner: asyncpg.Connection, app: asyncpg.Connection) -> None:
    alert_id = await _create_alert(owner)
    await app.execute("INSERT INTO alert_timeline (alert_id, event) VALUES ($1, 'created')", alert_id)
    assert await app.fetchval("SELECT count(*) FROM alert_timeline WHERE alert_id = $1", alert_id) == 1


@pytest.mark.parametrize("statement", ["UPDATE alert_timeline SET event = 'x'", "DELETE FROM alert_timeline"])
async def test_app_cannot_change_timeline(app: asyncpg.Connection, statement: str) -> None:
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app.execute(statement)


@pytest.mark.parametrize("table", JOURNAL_TABLES)
async def test_app_has_only_insert_and_select_on_journals(app: asyncpg.Connection, table: str) -> None:
    privileges = await app.fetch(
        "SELECT privilege_type FROM information_schema.role_table_grants "
        "WHERE grantee = 'alerthub_app' AND table_name = $1",
        table,
    )
    assert {row["privilege_type"] for row in privileges} == {"INSERT", "SELECT"}


async def test_app_cannot_bypass_through_partition(app: asyncpg.Connection) -> None:
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app.execute("UPDATE alert_timeline_default SET event = 'x'")


async def test_even_owner_cannot_update_delete_or_truncate_journal(owner: asyncpg.Connection) -> None:
    alert_id = await _create_alert(owner)
    await owner.execute("INSERT INTO alert_timeline (alert_id, event) VALUES ($1, 'created')", alert_id)
    for statement in (
        "UPDATE alert_timeline SET event = 'x'",
        "DELETE FROM alert_timeline",
        "TRUNCATE alert_timeline",
    ):
        with pytest.raises(asyncpg.InsufficientPrivilegeError, match="только для добавления"):
            await owner.execute(statement)


async def test_app_can_update_regular_tables(owner: asyncpg.Connection, app: asyncpg.Connection) -> None:
    # Обычные таблицы (не журналы) приложение меняет как обычно, например статус алерта.
    alert_id = await _create_alert(owner)
    await app.execute("UPDATE alerts SET status = 'notified', version = version + 1 WHERE id = $1", alert_id)
    assert await app.fetchval("SELECT status FROM alerts WHERE id = $1", alert_id) == "notified"


async def test_app_can_create_next_month_partition(app: asyncpg.Connection) -> None:
    # Плановая задача создаёт партиции заранее под ролью приложения (функция SECURITY DEFINER).
    name = await app.fetchval("SELECT alerthub_ensure_month_partition('audit_log', DATE '2030-01-01')")
    assert name == "audit_log_p203001"
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await app.execute("SELECT * FROM audit_log_p203001")
