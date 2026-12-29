"""Контракт событий TmsBridge (ТЗ 5.7; AGENTS 4, п. 13)."""

import copy
from datetime import UTC, datetime

import pytest

from helpers.contracts import errors, validator_for, validator_for_routing_key
from tms_mock.events import deterministic_message_id, employee_event, order_event, sample_trip_snapshot, trip_event

SCHEMA = "tms-events.schema.json"
NOW = datetime(2026, 11, 30, 10, 0, 0, tzinfo=UTC)


def _trip_event(event: str = "trip.opened") -> dict[str, object]:
    return trip_event(event, "900001", sample_trip_snapshot(NOW), changed_at=NOW)


@pytest.mark.parametrize("event", ["trip.opened", "trip.updated", "trip.closed"])
def test_trip_events_from_mock_are_valid(event: str) -> None:
    assert errors(validator_for_routing_key(SCHEMA, event), _trip_event(event)) == []


def test_order_cancelled_is_valid() -> None:
    message = {
        "schema_version": "1.0",
        "message_id": deterministic_message_id("900001", "order.cancelled", "2026-11-30T10:00:00.000000Z"),
        "event": "order.cancelled",
        "tms_trip_id": "900001",
        "snapshot_version": "2026-11-30T10:00:00.000000Z",
        "occurred_at": "2026-11-30T10:00:00.000000Z",
        "snapshot": {"tms_order_id": "660001", "cancelled_at": "2026-11-30T09:59:00Z"},
    }
    assert errors(validator_for_routing_key(SCHEMA, "order.cancelled"), message) == []
    assert errors(validator_for(SCHEMA), message) == []


def test_message_id_is_the_same_for_two_bridge_copies() -> None:
    # Две копии TmsBridge публикуют одно изменение — Alert Hub отбросит дубль по message_id.
    assert _trip_event()["message_id"] == _trip_event()["message_id"]
    assert _trip_event("trip.opened")["message_id"] != _trip_event("trip.updated")["message_id"]


def test_event_without_snapshot_version_is_rejected() -> None:
    message = _trip_event()
    del message["snapshot_version"]
    assert errors(validator_for_routing_key(SCHEMA, "trip.opened"), message)


def test_trip_event_with_order_snapshot_is_rejected() -> None:
    message = {**_trip_event(), "snapshot": {"tms_order_id": "660001", "cancelled_at": "2026-11-30T09:59:00Z"}}
    assert errors(validator_for(SCHEMA), message)


def test_fourth_compartment_and_fractional_degrees_are_rejected() -> None:
    message = copy.deepcopy(_trip_event())
    leg = message["snapshot"]["legs"][0]  # type: ignore[index]
    leg["compartments"].append({"compartment": 4, "setpoint": 0, "temp_min": 0, "temp_max": 1})
    assert errors(validator_for(SCHEMA), message)
    leg["compartments"].pop()
    leg["compartments"][0]["temp_max"] = 6.5
    assert errors(validator_for(SCHEMA), message)


def test_employee_without_tabn_is_accepted_for_tech_alert() -> None:
    # Сотрудник без TABN приходит как есть, Alert Hub создаёт TECH-EMPLOYEE (5.9).
    message = copy.deepcopy(_trip_event())
    message["snapshot"]["employees"][0]["tabn"] = None  # type: ignore[index]
    assert errors(validator_for(SCHEMA), message) == []


def test_trip_cancelled_is_valid() -> None:
    message = trip_event("trip.cancelled", "900001", {"cancelled_at": "2026-11-30T09:59:00Z"}, changed_at=NOW)
    assert errors(validator_for_routing_key(SCHEMA, "trip.cancelled"), message) == []
    assert errors(validator_for(SCHEMA), message) == []


def test_trip_without_trailer_and_point_without_coordinates_are_valid() -> None:
    message = copy.deepcopy(_trip_event())
    message["snapshot"]["trailer"] = None  # type: ignore[index]
    message["snapshot"]["legs"][0]["loading_point"].update(lat=None, lon=None, radius_m=None)  # type: ignore[index]
    assert errors(validator_for(SCHEMA), message) == []


@pytest.mark.parametrize("state", ["waiting", "in_trip", "gone"])
def test_order_updated_is_valid(state: str) -> None:
    message = order_event("660001", state, NOW)
    assert errors(validator_for_routing_key(SCHEMA, "order.updated"), message) == []
    assert errors(validator_for(SCHEMA), message) == []


def test_waiting_order_without_fields_is_rejected() -> None:
    message = {**order_event("660001", "waiting", NOW), "snapshot": {"state": "waiting"}}
    assert errors(validator_for_routing_key(SCHEMA, "order.updated"), message)


def test_employee_updated_is_valid_and_dismissed_needs_no_personal_data() -> None:
    working = {"active": True, "tabn": "1", "full_name": "Тест", "email": None, "phone": None, "position_code": "22"}
    titled = {**working, "position_title": "Бухгалтер"}
    for snapshot in (working, titled, {"active": False}):
        message = employee_event("3003", snapshot, NOW)
        assert errors(validator_for_routing_key(SCHEMA, "employee.updated"), message) == []
    assert errors(validator_for(SCHEMA), employee_event("3003", {"active": True}, NOW))
