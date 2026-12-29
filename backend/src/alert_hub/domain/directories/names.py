"""Справочники, которые администратор меняет без деплоя (ТЗ 6.2, FR-11; AGENTS 4, п. 22)."""

from enum import StrEnum


class DirectoryName(StrEnum):
    """Имя справочника в /api/v1/directories/{name} и в directory_heads / directory_revisions."""

    ALERT_TYPES = "alert_types"
    RECIPIENT_ROLES = "recipient_roles"
    RECIPIENT_RULES = "recipient_rules"
    NOTIFICATION_TEMPLATES = "notification_templates"
    LIVENESS_THRESHOLDS = "liveness_thresholds"
    ROLE_ASSIGNMENTS = "role_assignments"
    UNIT_MAPPINGS = "unit_mappings"
    PARAMETERS = "parameters"
    RETENTION_POLICIES = "retention_policies"
