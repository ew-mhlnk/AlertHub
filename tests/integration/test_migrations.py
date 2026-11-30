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
