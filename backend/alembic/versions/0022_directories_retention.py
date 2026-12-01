"""Ревизии всех справочников и сроки хранения (FR-11; AGENTS 4, пп. 22, 23).

- directory_heads: строка с ревизией 0 у каждого справочника — PUT с If-Match сверяет ревизию под её блокировкой.
- retention_policies: сроки по умолчанию из AGENTS 4, п. 23 (окончательные — за юристами, раздел 11).
- alerthub_drop_expired_partitions: удаляет месячные партиции журналов, которые целиком старше срока. У роли
  приложения нет прав DROP на журналы (п. 31), поэтому функция SECURITY DEFINER и принимает только журналы
  из белого списка.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

from alert_hub.adapters.db.migration_sql import APP_ROLE, run_statements

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DIRECTORIES = (
    "alert_types", "recipient_rules", "notification_templates", "liveness_thresholds", "role_assignments",
    "unit_mappings", "parameters", "retention_policies",
)  # fmt: skip

RETENTION_DAYS = {
    "alert_timeline": 1825,
    "alert_evidence": 1825,
    "deliveries": 365,
    "audit_log": 1825,
    "directory_revisions": 1825,
    "processed_messages": 7,
    "idempotency_keys": 1,
}

PARTITIONED = (
    "alert_timeline",
    "alert_evidence",
    "deliveries",
    "audit_log",
    "directory_revisions",
    "processed_messages",
)

_DROP_FUNCTION = f"""
CREATE FUNCTION alerthub_drop_expired_partitions(parent_table text, cutoff date) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    child text;
    month_start date;
    dropped integer := 0;
BEGIN
    IF parent_table <> ALL (ARRAY{list(PARTITIONED)}::text[]) THEN
        RAISE EXCEPTION 'Таблица % не входит в список журналов со сроком хранения', parent_table;
    END IF;
    FOR child IN
        SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
        WHERE i.inhparent = parent_table::regclass AND c.relname ~ ('^' || parent_table || '_p[0-9]{{6}}$')
        ORDER BY c.relname
    LOOP
        month_start := to_date(right(child, 6), 'YYYYMM');
        IF (month_start + interval '1 month')::date <= cutoff THEN
            EXECUTE format('DROP TABLE %I', child);
            dropped := dropped + 1;
        END IF;
    END LOOP;
    RETURN dropped;
END;
$$
"""


def upgrade() -> None:
    values = ", ".join(f"('{name}')" for name in DIRECTORIES)
    op.execute(f"INSERT INTO directory_heads (directory) VALUES {values} ON CONFLICT (directory) DO NOTHING")
    policies = ", ".join(f"('{kind}', {days})" for kind, days in RETENTION_DAYS.items())
    op.execute(f"INSERT INTO retention_policies (data_kind, retention_days) VALUES {policies} ON CONFLICT DO NOTHING")
    run_statements((
        _DROP_FUNCTION,
        "REVOKE ALL ON FUNCTION alerthub_drop_expired_partitions(text, date) FROM PUBLIC",
        f"GRANT EXECUTE ON FUNCTION alerthub_drop_expired_partitions(text, date) TO {APP_ROLE}",
    ))  # fmt: skip


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS alerthub_drop_expired_partitions(text, date)")
    kinds = ", ".join(f"'{kind}'" for kind in RETENTION_DAYS)
    op.execute(f"DELETE FROM retention_policies WHERE data_kind IN ({kinds})")
    op.execute("DELETE FROM directory_heads WHERE revision = 0")
