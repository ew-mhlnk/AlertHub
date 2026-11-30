"""SQL-помощники для миграций Alembic: права, партиции по месяцам, append-only журналы (AGENTS 4, п. 31).

asyncpg выполняет по одной команде за раз, поэтому каждый помощник возвращает кортеж отдельных команд,
а run_statements выполняет их по очереди внутри транзакции миграции.
"""

from collections.abc import Sequence

from alembic import op

APP_ROLE = "alerthub_app"
"""Роль, под которой работают API и воркеры. На журналах у неё только INSERT и SELECT."""

JOURNAL_TABLES: tuple[str, ...] = (
    "alert_timeline",
    "deliveries",
    "alert_evidence",
    "directory_revisions",
    "audit_log",
)
"""Журналы «только добавление»: изменения запрещены правами и триггером (AGENTS 3, п. 12)."""

_FORBID_CHANGE_FUNCTION = """
CREATE FUNCTION alerthub_forbid_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Таблица % только для добавления: % запрещён', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$
"""

_ENSURE_PARTITION_FUNCTION = """
CREATE FUNCTION alerthub_ensure_month_partition(parent_table text, month_start date) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
    partition_name text := format('%s_p%s', parent_table, to_char(month_start, 'YYYYMM'));
BEGIN
    IF month_start <> date_trunc('month', month_start)::date THEN
        RAISE EXCEPTION 'month_start должен быть первым днём месяца: %', month_start;
    END IF;
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L)',
        partition_name, parent_table, month_start, (month_start + interval '1 month')::date
    );
    -- Приложение работает только через родительскую таблицу; прямой доступ к партиции не нужен.
    EXECUTE format('REVOKE ALL ON %I FROM alerthub_app', partition_name);
    RETURN partition_name;
END;
$$
"""

CREATE_FOUNDATION_FUNCTIONS: tuple[str, ...] = (
    _FORBID_CHANGE_FUNCTION,
    _ENSURE_PARTITION_FUNCTION,
    "REVOKE ALL ON FUNCTION alerthub_ensure_month_partition(text, date) FROM PUBLIC",
    f"GRANT EXECUTE ON FUNCTION alerthub_ensure_month_partition(text, date) TO {APP_ROLE}",
)

DROP_FOUNDATION_FUNCTIONS: tuple[str, ...] = (
    "DROP FUNCTION IF EXISTS alerthub_ensure_month_partition(text, date)",
    "DROP FUNCTION IF EXISTS alerthub_forbid_change()",
)

GRANT_DEFAULT_PRIVILEGES: tuple[str, ...] = (
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}",
    f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}",
)

REVOKE_DEFAULT_PRIVILEGES: tuple[str, ...] = (
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {APP_ROLE}",
    f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}",
)


def run_statements(statements: Sequence[str]) -> None:
    """Выполняет команды по одной в текущей транзакции миграции."""
    for statement in statements:
        op.execute(statement)


def create_monthly_partitions(table: str, months_ahead: int) -> tuple[str, ...]:
    """Команды: партиция DEFAULT и партиции с текущего месяца на months_ahead месяцев вперёд.

    DEFAULT ловит строки вне созданных месяцев, чтобы вставка никогда не падала из-за отсутствия партиции.
    Следующие месяцы создаёт плановая задача retention (scheduled_jobs).
    """
    return (
        f"CREATE TABLE {table}_default PARTITION OF {table} DEFAULT",
        f"REVOKE ALL ON {table}_default FROM {APP_ROLE}",
        f"""
        SELECT alerthub_ensure_month_partition('{table}', month_start::date)
        FROM generate_series(
            date_trunc('month', now() AT TIME ZONE 'UTC'),
            date_trunc('month', now() AT TIME ZONE 'UTC') + interval '{months_ahead} month',
            interval '1 month'
        ) AS month_start
        """,
    )


def make_append_only(table: str) -> tuple[str, ...]:
    """Команды: у приложения на журнале только INSERT и SELECT, а триггер запрещает UPDATE, DELETE, TRUNCATE всем."""
    return (
        *allow_insert_select_only(table),
        f"""
        CREATE TRIGGER {table}_forbid_change BEFORE UPDATE OR DELETE ON {table}
        FOR EACH ROW EXECUTE FUNCTION alerthub_forbid_change()
        """,
        f"""
        CREATE TRIGGER {table}_forbid_truncate BEFORE TRUNCATE ON {table}
        FOR EACH STATEMENT EXECUTE FUNCTION alerthub_forbid_change()
        """,
    )


def allow_insert_select_only(table: str) -> tuple[str, ...]:
    """Команды: приложению только INSERT и SELECT (например, processed_messages чистится удалением партиций)."""
    return (
        f"REVOKE ALL ON {table} FROM {APP_ROLE}",
        f"GRANT SELECT, INSERT ON {table} TO {APP_ROLE}",
    )
