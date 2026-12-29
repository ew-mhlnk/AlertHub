"""Миграции (этап 0): все сущности раздела 6 созданы, откат и повторный накат работают (AGENTS 9.6)."""

import asyncpg

from helpers.database import MigratedDatabase, run_alembic

SPEC_AND_D5_TABLES = {
    # ТЗ 6.1
    "employees", "external_identities", "trips", "trip_criteria", "geofences", "trip_responsibles", "units",
    "last_seen", "alert_types", "recipient_rules", "alerts", "alert_assignments", "alert_timeline", "deliveries",
    "reaction_links", "processed_messages", "api_clients", "webhook_subscriptions",
    # D-5 и раздел 4 AGENTS.md
    "trip_legs", "trip_unit_periods", "unit_sequences", "alert_evidence", "directory_revisions", "directory_heads",
    "audit_log", "scheduled_jobs", "idempotency_keys", "role_assignments", "retention_policies", "dlq_messages",
    "notification_templates", "liveness_thresholds", "parameters",
    # D-16, D-18
    "recipient_roles", "tms_orders",
}  # fmt: skip


async def _tables(connection: asyncpg.Connection) -> set[str]:
    rows = await connection.fetch(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') AND NOT c.relispartition"
    )
    return {row["relname"] for row in rows}


async def test_all_entities_exist(owner: asyncpg.Connection) -> None:
    assert SPEC_AND_D5_TABLES - await _tables(owner) == set()


async def test_journals_are_partitioned_by_month(owner: asyncpg.Connection) -> None:
    rows = await owner.fetch(
        "SELECT parent.relname AS parent, child.relname AS child FROM pg_inherits i "
        "JOIN pg_class parent ON parent.oid = i.inhparent JOIN pg_class child ON child.oid = i.inhrelid"
    )
    months = await owner.fetch(
        "SELECT to_char(month, 'YYYYMM') AS suffix FROM generate_series("
        "date_trunc('month', now() AT TIME ZONE 'UTC'), "
        "date_trunc('month', now() AT TIME ZONE 'UTC') + interval '2 month', interval '1 month') AS month"
    )
    partitions = {(row["parent"], row["child"]) for row in rows}
    for table in (
        "alert_timeline",
        "deliveries",
        "alert_evidence",
        "directory_revisions",
        "audit_log",
        "processed_messages",
    ):
        # DEFAULT + текущий месяц + 2 следующих.
        expected = {(table, f"{table}_default")} | {(table, f"{table}_p{month['suffix']}") for month in months}
        assert expected <= partitions, table


async def test_downgrade_to_base_and_upgrade_again(test_database: MigratedDatabase) -> None:
    run_alembic(test_database, "downgrade", "base")
    connection = await asyncpg.connect(test_database.owner_url)
    try:
        assert await _tables(connection) == {"alembic_version"}
    finally:
        await connection.close()
    run_alembic(test_database, "upgrade", "head")
    connection = await asyncpg.connect(test_database.owner_url)
    try:
        assert SPEC_AND_D5_TABLES - await _tables(connection) == set()
    finally:
        await connection.close()


async def test_reefer_codes_and_trip_temperature_seed(owner: asyncpg.Connection) -> None:
    # 0017: коды REGIMHOU по метаданным TMS (2 Start/Stop, 3 Continuous) и TECH-TRIP-TEMP менеджеру (D-9).
    codes = await owner.fetchval("SELECT value::text FROM parameters WHERE key = 'reefer_mode_codes'")
    assert codes == '{"2": "auto", "3": "continuous"}'
    roles = await owner.fetch(
        "SELECT level, role FROM recipient_rules WHERE alert_type_code = 'TECH-TRIP-TEMP' ORDER BY level"
    )
    assert [(row["level"], row["role"]) for row in roles] == [(0, "manager"), (1, "dispatcher")]


async def test_reefer_codes_edited_by_admin_survive_downgrade(test_database: MigratedDatabase) -> None:
    connection = await asyncpg.connect(test_database.owner_url)
    try:
        await connection.execute("UPDATE parameters SET value = '{\"5\": \"auto\"}' WHERE key = 'reefer_mode_codes'")
        run_alembic(test_database, "downgrade", "0016")
        codes = await connection.fetchval("SELECT value::text FROM parameters WHERE key = 'reefer_mode_codes'")
        assert codes == '{"5": "auto"}'  # миграция меняет только своё же допущение
        run_alembic(test_database, "upgrade", "head")
        await connection.execute(
            'UPDATE parameters SET value = \'{"2": "auto", "3": "continuous"}\' WHERE key = \'reefer_mode_codes\''
        )
    finally:
        await connection.close()


async def test_order_hygiene_seed(owner: asyncpg.Connection) -> None:
    # 0028: просьбы заполнить даты и координаты — менеджеру; текст про температуру называет заказ (D-14).
    rows = await owner.fetch(
        "SELECT alert_type_code, role FROM recipient_rules WHERE level = 0 "
        "AND alert_type_code IN ('TECH-TRIP-DATES', 'TECH-TRIP-POINT') ORDER BY alert_type_code"
    )
    assert [tuple(row) for row in rows] == [("TECH-TRIP-DATES", "manager"), ("TECH-TRIP-POINT", "manager")]
    bodies = await owner.fetch("SELECT body FROM notification_templates WHERE alert_type_code = 'TECH-TRIP-TEMP'")
    assert len(bodies) == 2 and all("{tms_order_id}" in row["body"] for row in bodies)


async def test_roles_and_urgent_types_seed(owner: asyncpg.Connection) -> None:
    # 0029: прежние роли стали справочником; 0030: срочным типам одного кабинета мало (D-16, D-17).
    roles = await owner.fetch("SELECT code, position_codes FROM recipient_roles ORDER BY code")
    assert [row["code"] for row in roles] == ["admin", "dispatcher", "driver", "manager", "security", "tech"]
    urgent = await owner.fetch("SELECT code FROM alert_types WHERE urgent ORDER BY code")
    assert [row["code"] for row in urgent] == ["FR-1", "FR-1c", "FR-2", "FR-3", "FR-4"]
    keys = await owner.fetch("SELECT dedup_template FROM alert_types WHERE code = 'TECH-TRIP-TEMP'")
    assert keys[0]["dedup_template"] == "TECH-TRIP-TEMP:order:{order_id}"


async def test_working_hours_seed(owner: asyncpg.Connection) -> None:
    # 0032: просьбы по заказу и документы молчат ночью, срочные алерты — круглосуточно (D-20).
    rows = await owner.fetch("SELECT code FROM alert_types WHERE office_hours AND NOT urgent ORDER BY code")
    assert [row["code"] for row in rows] == ["FR-5", "FR-6", "TECH-TRIP-DATES", "TECH-TRIP-POINT", "TECH-TRIP-TEMP"]
    assert await owner.fetchval("SELECT count(*) FROM alert_types WHERE office_hours AND urgent") == 0
