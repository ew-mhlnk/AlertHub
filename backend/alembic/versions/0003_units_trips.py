"""Трекеры и рейсы: units, seq, LastSeen, рейсы, задания, критерии, геозоны, перецепки (ТЗ 5.6, 5.7, 6.1; D-5).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from alert_hub.adapters.db.migration_columns import created_at, foreign_uuid, one_of, utc_time, uuid_pk

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _create_units()
    _create_unit_sequences_and_last_seen()
    _create_trips()
    _create_trip_legs()
    _create_trip_criteria()
    _create_geofences()
    _create_trip_responsibles()
    _create_trip_unit_periods()


def _create_units() -> None:
    op.create_table(
        "units",
        sa.Column("unit_id", sa.Text(), primary_key=True, comment="ID трекера в PFT"),
        sa.Column("plate", sa.Text(), nullable=True),
        sa.Column("tms_trailer_id", sa.Text(), nullable=True, comment="TPRICEP.KPRIC; сопоставление — справочник"),
        sa.Column("maintenance_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
        utc_time("maintenance_until", nullable=True),
        sa.Column("maintenance_reason", sa.Text(), nullable=True),
        created_at(),
    )
    op.create_index("ix_units_tms_trailer_id", "units", ["tms_trailer_id"])


def _create_unit_sequences_and_last_seen() -> None:
    # seq сквозной по трекеру (AGENTS 4, п. 3); epoch растёт при сбросе счётчика (п. 19).
    op.create_table(
        "unit_sequences",
        sa.Column("unit_id", sa.Text(), sa.ForeignKey("units.unit_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_seq", sa.BigInteger(), nullable=False),
        utc_time("last_recorded_at", nullable=True),
        created_at("updated_at"),
    )
    op.create_table(
        "last_seen",
        sa.Column("unit_id", sa.Text(), sa.ForeignKey("units.unit_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("sensor", sa.Text(), primary_key=True),
        utc_time("last_recorded_at"),
        utc_time("last_received_at"),
    )


def _create_trips() -> None:
    op.create_table(
        "trips",
        uuid_pk(),
        sa.Column("tms_trip_id", sa.Text(), nullable=False, comment="TGREIS.KREIS"),
        sa.Column("status", sa.Text(), nullable=False),
        utc_time("planned_start"),
        utc_time("planned_end", nullable=True),
        utc_time("closed_at", nullable=True),
        sa.Column("tms_waybill_id", sa.Text(), nullable=True, comment="TGREIS.KPUTLIST"),
        sa.Column("tractor_id", sa.Text(), nullable=True, comment="TPUTLIST.KAVTO"),
        utc_time("snapshot_version", nullable=False),
        created_at(),
        created_at("updated_at"),
        one_of("status", ("open", "closed", "cancelled"), "ck_trips_status"),
        sa.UniqueConstraint("tms_trip_id", name="uq_trips_tms_trip_id"),
    )


def _create_trip_legs() -> None:
    op.create_table(
        "trip_legs",
        uuid_pk(),
        foreign_uuid("trip_id", "trips.id", ondelete="CASCADE"),
        sa.Column("tms_leg_id", sa.Text(), nullable=False),
        sa.Column("tms_order_id", sa.Text(), nullable=False, comment="TIREIS.KZAC"),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("is_reefer", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reefer_mode", sa.Text(), nullable=True, comment="continuous | auto, по справочнику кодов REGIMHOU"),
        sa.Column("reefer_mode_code", sa.Integer(), nullable=True, comment="TIREIS.REGIMHOU как есть"),
        one_of("status", ("pending", "active", "completed", "cancelled"), "ck_trip_legs_status"),
        sa.CheckConstraint("reefer_mode IS NULL OR reefer_mode IN ('continuous', 'auto')", name="ck_trip_legs_mode"),
        sa.UniqueConstraint("trip_id", "tms_leg_id", name="uq_trip_legs_trip_leg"),
    )
    op.create_index("ix_trip_legs_tms_order_id", "trip_legs", ["tms_order_id"])


def _create_trip_criteria() -> None:
    op.create_table(
        "trip_criteria",
        uuid_pk(),
        foreign_uuid("trip_leg_id", "trip_legs.id", ondelete="CASCADE"),
        sa.Column("compartment", sa.SmallInteger(), nullable=False),
        sa.Column("temp_min", sa.Integer(), nullable=True),
        sa.Column("temp_max", sa.Integer(), nullable=True),
        sa.Column("setpoint", sa.Integer(), nullable=True),
        sa.Column("setpoint_tolerance", sa.Integer(), nullable=True),
        sa.CheckConstraint("compartment BETWEEN 1 AND 3", name="ck_trip_criteria_compartment"),
        sa.CheckConstraint(
            "temp_min IS NULL OR temp_max IS NULL OR temp_min <= temp_max", name="ck_trip_criteria_range"
        ),
        sa.UniqueConstraint("trip_leg_id", "compartment", name="uq_trip_criteria_leg_compartment"),
    )


def _create_geofences() -> None:
    op.create_table(
        "geofences",
        uuid_pk(),
        foreign_uuid("trip_leg_id", "trip_legs.id", ondelete="CASCADE"),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("tms_point_id", sa.Text(), nullable=True),
        sa.Column("center_lat", sa.Float(), nullable=False),
        sa.Column("center_lon", sa.Float(), nullable=False),
        sa.Column("radius_m", sa.Float(), nullable=False),
        sa.Column("area", postgresql.JSONB(), nullable=False, comment="Полигон GeoJSON, без PostGIS (AGENTS 1)"),
        one_of("kind", ("loading", "unloading"), "ck_geofences_kind"),
        sa.CheckConstraint("radius_m > 0", name="ck_geofences_radius"),
    )
    op.create_index("ix_geofences_trip_leg_id", "geofences", ["trip_leg_id"])


def _create_trip_responsibles() -> None:
    op.create_table(
        "trip_responsibles",
        uuid_pk(),
        foreign_uuid("trip_id", "trips.id", ondelete="CASCADE"),
        foreign_uuid("employee_id", "employees.id"),
        sa.Column("role", sa.Text(), nullable=False),
        one_of("role", ("driver", "manager"), "ck_trip_responsibles_role"),
        sa.UniqueConstraint("trip_id", "employee_id", "role", name="uq_trip_responsibles"),
    )


def _create_trip_unit_periods() -> None:
    op.create_table(
        "trip_unit_periods",
        uuid_pk(),
        foreign_uuid("trip_id", "trips.id", ondelete="CASCADE"),
        sa.Column("unit_id", sa.Text(), sa.ForeignKey("units.unit_id"), nullable=False),
        utc_time("valid_from"),
        utc_time("valid_to", nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="ck_trip_unit_periods_range"),
    )
    # Binding ищет рейс по (unit_id, recorded_at) — AGENTS 4, п. 4.
    op.create_index("ix_trip_unit_periods_unit_from", "trip_unit_periods", ["unit_id", "valid_from"])


def downgrade() -> None:
    for table in (
        "trip_unit_periods",
        "trip_responsibles",
        "geofences",
        "trip_criteria",
        "trip_legs",
        "trips",
        "last_seen",
        "unit_sequences",
        "units",
    ):
        op.drop_table(table)
