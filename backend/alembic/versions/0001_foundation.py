"""Основа: права роли приложения по умолчанию и SQL-функции для партиций и журналов (AGENTS 4, п. 31).

Revision ID: 0001
Revises:
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alert_hub.adapters.db.migration_sql import (
    CREATE_FOUNDATION_FUNCTIONS,
    DROP_FOUNDATION_FUNCTIONS,
    GRANT_DEFAULT_PRIVILEGES,
    REVOKE_DEFAULT_PRIVILEGES,
    run_statements,
)

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    run_statements(GRANT_DEFAULT_PRIVILEGES)
    run_statements(CREATE_FOUNDATION_FUNCTIONS)


def downgrade() -> None:
    run_statements(DROP_FOUNDATION_FUNCTIONS)
    run_statements(REVOKE_DEFAULT_PRIVILEGES)
