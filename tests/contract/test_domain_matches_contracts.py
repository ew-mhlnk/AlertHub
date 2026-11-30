"""Перечисления домена совпадают с контрактами: код и схемы не разошлись (AGENTS 4, п. 30)."""

from enum import StrEnum

import pytest

from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, Reaction, Resolution
from alert_hub.domain.models.enums import Channel, IdentitySystem, Severity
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
    ],
)
def test_openapi_enum_matches_domain(enum_type: type[StrEnum], schema_name: str) -> None:
    schema = load_openapi()["components"]["schemas"][schema_name]
    assert set(schema["enum"]) == {member.value for member in enum_type}


def test_webhook_alert_statuses_match_domain() -> None:
    alert_schema = load_schema("webhook-events.schema.json")["$defs"]["alertSummary"]
    assert set(alert_schema["properties"]["status"]["enum"]) == {member.value for member in AlertStatus}
