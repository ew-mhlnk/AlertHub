"""Этап 3: снимок матрицы в назначениях, сводки в журнале доставки, резервная попытка (FR-30, FR-51, FR-52).

- alert_assignments: роль, SLA, каналы и резервный канал на момент назначения — правка справочника не меняет
  уже созданные назначения (AGENTS 4, п. 22); один активный получатель-сотрудник на алерт (FR-31).
- deliveries: статус digested (уведомление ушло в сводку, AGENTS 4, п. 26) и признак резервной попытки.
- alert_types.digest_allowed: можно ли склеивать уведомления типа в сводку (FR-3, FR-4 — никогда).

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = "('driver', 'manager', 'dispatcher', 'security', 'tech', 'admin')"
CHANNELS = "ARRAY['mail', 'viber', 'telegram', 'truckoffice', 'webhook']::text[]"
OLD_DELIVERY_STATUSES = "('delivered', 'temporary_failure', 'permanent_failure')"
NEW_DELIVERY_STATUSES = "('delivered', 'temporary_failure', 'permanent_failure', 'digested')"
TERMINAL_ASSIGNMENT = "('resolved', 'reassigned', 'rejected')"


def upgrade() -> None:
    _extend_assignments()
    _extend_deliveries()
    op.add_column(
        "alert_types",
        sa.Column("digest_allowed", sa.Boolean(), nullable=False, server_default=sa.true(),
                  comment="Можно ли объединять уведомления типа в сводку (AGENTS 4, п. 26)"),
    )  # fmt: skip
    op.execute("UPDATE alert_types SET digest_allowed = false WHERE code IN ('FR-3', 'FR-4')")


def _extend_assignments() -> None:
    op.add_column("alert_assignments", sa.Column("role", sa.Text(), nullable=True))
    op.add_column("alert_assignments", sa.Column("sla_sec", sa.Integer(), nullable=False, server_default="0"))
    op.add_column(
        "alert_assignments",
        sa.Column("channels", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'")),
    )
    op.add_column("alert_assignments", sa.Column("fallback_channel", sa.Text(), nullable=True))
    op.create_check_constraint("ck_alert_assignments_role", "alert_assignments", f"role IS NULL OR role IN {ROLES}")
    op.create_check_constraint("ck_alert_assignments_sla", "alert_assignments", "sla_sec >= 0")
    op.create_check_constraint("ck_alert_assignments_channels", "alert_assignments", f"channels <@ {CHANNELS}")
    # Один активный получатель на сотрудника: у него один статус реакции и один SLA (FR-31, FR-40).
    op.create_index(
        "uq_alert_assignments_active_employee",
        "alert_assignments",
        ["alert_id", "employee_id"],
        unique=True,
        postgresql_where=sa.text(f"status NOT IN {TERMINAL_ASSIGNMENT}"),
    )


def _extend_deliveries() -> None:
    op.drop_constraint("ck_deliveries_status", "deliveries", type_="check")
    op.create_check_constraint("ck_deliveries_status", "deliveries", f"status IN {NEW_DELIVERY_STATUSES}")
    op.add_column("deliveries", sa.Column("is_fallback", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Сводка ищет отложенные уведомления сотрудника, а шторм — сколько он получил за окно (п. 26).
    op.create_index("ix_deliveries_assignment_channel", "deliveries", ["assignment_id", "channel", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_deliveries_assignment_channel", table_name="deliveries")
    op.drop_column("deliveries", "is_fallback")
    op.drop_constraint("ck_deliveries_status", "deliveries", type_="check")
    # Строки digested журнал хранит вечно (только добавление), поэтому старая проверка — NOT VALID.
    op.execute(
        "ALTER TABLE deliveries ADD CONSTRAINT ck_deliveries_status "
        f"CHECK (status IN {OLD_DELIVERY_STATUSES}) NOT VALID"
    )
    op.drop_column("alert_types", "digest_allowed")
    op.drop_index("uq_alert_assignments_active_employee", table_name="alert_assignments")
    for constraint in ("ck_alert_assignments_channels", "ck_alert_assignments_sla", "ck_alert_assignments_role"):
        op.drop_constraint(constraint, "alert_assignments", type_="check")
    for column in ("fallback_channel", "channels", "sla_sec", "role"):
        op.drop_column("alert_assignments", column)
