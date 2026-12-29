"""Перечисления домена совпадают с контрактами: код и схемы не разошлись (AGENTS 4, п. 30)."""

import re
from enum import StrEnum

import pytest

from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, Reaction, Resolution
from alert_hub.domain.models.enums import AlertCategory, Channel, IdentitySystem, RecipientRole, Severity
from helpers.contracts import load_openapi, load_schema


@pytest.mark.parametrize(
    ("enum_type", "schema_name"),
    [
        (AlertStatus, "AlertStatus"),
        (AssignmentStatus, "AssignmentStatus"),
        (Reaction, "ReactionKind"),
        (Resolution, "Resolution"),
        (Severity, "Severity"),
        (Channel, "Channel"),
        (IdentitySystem, "IdentitySystem"),
        (AlertCategory, "AlertCategory"),
    ],
)
def test_openapi_enum_matches_domain(enum_type: type[StrEnum], schema_name: str) -> None:
    schema = load_openapi()["components"]["schemas"][schema_name]
    assert set(schema["enum"]) == {member.value for member in enum_type}


def test_directory_categories_match_domain() -> None:
    schema = load_schema("directories.schema.json")["$defs"]["alert_types"]["properties"]["category"]
    assert set(schema["enum"]) == {member.value for member in AlertCategory}


def test_webhook_alert_statuses_match_domain() -> None:
    alert_schema = load_schema("webhook-events.schema.json")["$defs"]["alertSummary"]
    assert set(alert_schema["properties"]["status"]["enum"]) == {member.value for member in AlertStatus}


def test_builtin_roles_are_listed_in_contract() -> None:
    # Роль — код из справочника (D-16): контракт задаёт вид кода и называет роли, которые есть сразу.
    schema = load_openapi()["components"]["schemas"]["RecipientRole"]
    builtin = {value for value in vars(RecipientRole).values() if isinstance(value, RecipientRole)}
    assert set(schema["examples"]) == builtin
    assert all(re.fullmatch(schema["pattern"], role) for role in builtin)
