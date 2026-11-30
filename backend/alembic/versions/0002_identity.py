"""Identity: сотрудники и их ID во внешних системах (ТЗ 5.9, 6.1; AGENTS 4, п. 23).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import created_at, foreign_uuid, one_of, utc_time, uuid_pk

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IDENTITY_SYSTEMS = ("tms", "truckoffice", "telegram", "viber", "email")


def upgrade() -> None:
    # Персональные данные — только в этих двух таблицах. После псевдонимизации ФИО и контакты стираются,
    # а табельный номер остаётся только хэшем, поэтому журналы со ссылкой на employee_id остаются целыми.
    op.create_table(
        "employees",
        uuid_pk(),
        sa.Column("tabn_hash", sa.Text(), nullable=False, comment="HMAC табельного номера TSOTR.TABN"),
        sa.Column("tabn", sa.Text(), nullable=True, comment="Табельный номер; NULL после псевдонимизации"),
        sa.Column("full_name", sa.Text(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        foreign_uuid("supervisor_id", "employees.id", nullable=True, ondelete="SET NULL"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        utc_time("pseudonymized_at", nullable=True),
        created_at(),
        created_at("updated_at"),
        sa.UniqueConstraint("tabn_hash", name="uq_employees_tabn_hash"),
    )
    op.create_table(
        "external_identities",
        uuid_pk(),
        foreign_uuid("employee_id", "employees.id", ondelete="CASCADE"),
        sa.Column("system", sa.Text(), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        created_at(),
        one_of("system", IDENTITY_SYSTEMS, "ck_external_identities_system"),
        sa.UniqueConstraint("system", "external_id", name="uq_external_identities_system_external_id"),
    )
    op.create_index("ix_external_identities_employee_id", "external_identities", ["employee_id"])


def downgrade() -> None:
    op.drop_table("external_identities")
    op.drop_table("employees")
