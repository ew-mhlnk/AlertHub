"""Контракты POST /events (7.1) и тела webhooks (7.2; AGENTS 4, п. 28)."""

from uuid import uuid4

import pytest

from helpers.contracts import errors, validator_for

EVENT = {
    "event_id": "to-77812",
    "source": "truckoffice",
    "type": "unit.service_started",
    "occurred_at": "2026-11-30T10:00:00Z",
    "subject": {"kind": "unit", "id": "PFT-1001"},
    "payload": {"reason": "ремонт"},
}

WEBHOOK = {
    "event_id": str(uuid4()),
    "event_type": "alert.created",
    "schema_version": "1.0",
    "occurred_at": "2026-11-30T10:00:00Z",
    "data": {
        "alert": {
            "id": str(uuid4()),
            "type_code": "FR-1",
            "severity": "medium",
            "status": "created",
            "resolution": None,
            "late": False,
            "tms_trip_id": "900001",
            "unit_id": "PFT-1001",
            "compartment": 1,
            "triggered_at": "2026-11-30T09:58:00Z",
            "resolved_at": None,
        }
    },
}


def test_event_example_is_valid() -> None:
    assert errors(validator_for("events.schema.json"), EVENT) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [("source", "TruckOffice"), ("type", "started"), ("occurred_at", "2026-11-30 10:00"), ("subject", {"kind": "car"})],
)
def test_bad_event_is_rejected(field: str, value: object) -> None:
    assert errors(validator_for("events.schema.json"), {**EVENT, field: value})


def test_webhook_example_is_valid() -> None:
    assert errors(validator_for("webhook-events.schema.json"), WEBHOOK) == []


def test_webhook_without_event_id_is_rejected() -> None:
    body = {key: value for key, value in WEBHOOK.items() if key != "event_id"}
    assert errors(validator_for("webhook-events.schema.json"), body)


def test_webhook_unknown_event_type_is_rejected() -> None:
    assert errors(validator_for("webhook-events.schema.json"), {**WEBHOOK, "event_type": "alert.deleted"})
