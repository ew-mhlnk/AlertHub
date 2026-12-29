"""Где в PostgreSQL лежит каждый справочник и как заменяются его записи (FR-11; AGENTS 4, п. 22).

Способы замены (Missing):
- REPLACE_ALL — у записей нет своего ключа и на них никто не ссылается: старые удаляются, новые вставляются;
- DELETE — запись по ключу обновляется, отсутствующая удаляется (если она нужна алертам — ошибка БД);
- FORBID — отсутствующие ключи удалять нельзя (параметры читает код: без ключа сервис не настроится);
- CLEAR — у отсутствующих трекеров стирается сопоставление, сам трекер остаётся (его знает PFT).
"""

from dataclasses import dataclass
from enum import StrEnum

from alert_hub.domain.directories.names import DirectoryName


class Missing(StrEnum):
    """Что делать с записями, которых нет в новом содержимом."""

    REPLACE_ALL = "replace_all"
    DELETE = "delete"
    FORBID = "forbid"
    CLEAR = "clear"


@dataclass(frozen=True, slots=True)
class DirectoryTable:
    """Таблица справочника: столбцы записи, ключ, порядок чтения и способ замены."""

    table: str
    columns: tuple[str, ...]
    order_by: str
    missing: Missing
    key: str | None = None
    where: str = "TRUE"

    def select_sql(self) -> str:
        """Записи как JSON-объекты в устойчивом порядке."""
        pairs = ", ".join(f"'{column}', {column}" for column in self.columns)
        return (
            f"SELECT jsonb_build_object({pairs}) AS item FROM {self.table} WHERE {self.where} ORDER BY {self.order_by}"
        )

    def insert_sql(self) -> str:
        """Вставка из JSON-массива :items; с ключом — обновление существующих записей."""
        columns = ", ".join(self.columns)
        source = f"jsonb_populate_recordset(NULL::{self.table}, CAST(:items AS jsonb))"
        insert = f"INSERT INTO {self.table} ({columns}) SELECT {columns} FROM {source}"
        if self.key is None:
            return insert
        updates = ", ".join(f"{column} = EXCLUDED.{column}" for column in self.columns if column != self.key)
        return f"{insert} ON CONFLICT ({self.key}) DO UPDATE SET {updates}"

    def missing_sql(self) -> str:
        """Действие над записями, ключей которых нет в :keys."""
        if self.missing is Missing.REPLACE_ALL:
            return f"DELETE FROM {self.table}"
        if self.missing is Missing.DELETE:
            return f"DELETE FROM {self.table} WHERE {self.key} <> ALL(:keys)"
        if self.missing is Missing.FORBID:
            return f"SELECT {self.key} FROM {self.table} WHERE {self.key} <> ALL(:keys) ORDER BY {self.key}"
        cleared = ", ".join(f"{column} = NULL" for column in self.columns if column != self.key)
        return f"UPDATE {self.table} SET {cleared} WHERE {self.key} <> ALL(:keys) AND {self.where}"


_ALERT_TYPE_COLUMNS = (
    "code", "title", "default_severity", "trigger_delay_sec", "auto_resolve_window_sec", "closing_policy",
    "auto_resolvable", "late_policy", "dedup_template", "evidence_before_sec", "rule_settings", "active",
    "digest_allowed", "notify_all_levels", "category", "urgent", "office_hours",
)  # fmt: skip

DIRECTORY_TABLES: dict[DirectoryName, DirectoryTable] = {
    DirectoryName.ALERT_TYPES: DirectoryTable("alert_types", _ALERT_TYPE_COLUMNS, "code", Missing.DELETE, "code"),
    DirectoryName.RECIPIENT_ROLES: DirectoryTable(
        "recipient_roles", ("code", "title", "position_codes"), "code", Missing.DELETE, "code"
    ),
    DirectoryName.RECIPIENT_RULES: DirectoryTable(
        "recipient_rules",
        ("alert_type_code", "level", "role", "sla_sec", "reaction_required", "channels", "fallback_channel"),
        "alert_type_code, level, role",
        Missing.REPLACE_ALL,
    ),
    DirectoryName.NOTIFICATION_TEMPLATES: DirectoryTable(
        "notification_templates",
        ("alert_type_code", "purpose", "channel", "locale", "subject", "body"),
        "alert_type_code NULLS FIRST, purpose, channel, locale",
        Missing.REPLACE_ALL,
    ),
    DirectoryName.LIVENESS_THRESHOLDS: DirectoryTable(
        "liveness_thresholds",
        ("subject", "context", "level", "silence_sec", "role"),
        "subject, context, level",
        Missing.REPLACE_ALL,
    ),
    DirectoryName.ROLE_ASSIGNMENTS: DirectoryTable(
        "role_assignments",
        ("role", "employee_id", "branch", "duty_schedule", "valid_from", "valid_to"),
        "role, employee_id, valid_from NULLS FIRST",
        Missing.REPLACE_ALL,
    ),
    DirectoryName.UNIT_MAPPINGS: DirectoryTable(
        "units",
        ("unit_id", "plate", "tms_trailer_id"),
        "unit_id",
        Missing.CLEAR,
        "unit_id",
        where="(plate IS NOT NULL OR tms_trailer_id IS NOT NULL)",
    ),
    DirectoryName.PARAMETERS: DirectoryTable(
        "parameters", ("key", "value", "description"), "key", Missing.FORBID, "key"
    ),
    DirectoryName.RETENTION_POLICIES: DirectoryTable(
        "retention_policies", ("data_kind", "retention_days"), "data_kind", Missing.DELETE, "data_kind"
    ),
}
