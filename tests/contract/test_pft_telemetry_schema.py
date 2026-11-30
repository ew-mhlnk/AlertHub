"""Контракт PFT (ТЗ 5.2): корректные сообщения проходят, битые — нет (такие уходят в DLQ)."""

import copy
from datetime import UTC, datetime

import pytest

from helpers.contracts import errors, load_schema, validator_for, validator_for_routing_key
from pft_mock import messages

SCHEMA = "pft-telemetry.schema.json"
NOW = datetime(2026, 11, 30, 10, 0, 0, tzinfo=UTC)


def _base(seq: int = 105) -> dict[str, object]:
    return messages.envelope("PFT-1001", seq, NOW, messages.Position(53.9, 27.56))


VALID_EXAMPLES: dict[str, dict[str, object]] = {
    "telemetry.reading.temperature": messages.temperature(_base(), {1: 4.4, 2: -18.2}),
    "telemetry.reading.reefer": messages.reefer(_base(), "continuous", {1: 4, 2: -18}),
    "telemetry.reading.position": _base(),
    "telemetry.event.reefer_change": {
        **_base(),
        "payload": {"field": "setpoint", "compartment": 1, "value": 2, "previous_value": 4},
    },
    "telemetry.event.door": messages.door(_base(), "open", "closed"),
    "telemetry.event.panic_button": messages.trigger(_base(), "triggered"),
    "telemetry.event.cargo_alarm": messages.trigger(_base(), "reset"),
    "telemetry.event.sensor_fault": {**_base(), "payload": {"sensor": "t1", "compartment": 1, "fault_code": "E12"}},
    "pft.heartbeat": messages.heartbeat(NOW),
}


def test_every_routing_key_from_spec_has_a_schema() -> None:
    routing_keys = set(load_schema(SCHEMA)["x-routing-keys"])
    assert routing_keys == set(VALID_EXAMPLES)


@pytest.mark.parametrize("routing_key", sorted(VALID_EXAMPLES))
def test_valid_message_passes(routing_key: str) -> None:
    validator = validator_for_routing_key(SCHEMA, routing_key)
    assert errors(validator, VALID_EXAMPLES[routing_key]) == []


def test_unknown_fields_are_allowed_within_same_major_version() -> None:
    # AGENTS 4, п. 28: тот же major — неизвестные поля игнорируются.
    message = {**VALID_EXAMPLES["telemetry.event.door"], "schema_version": "1.7", "firmware": "x"}
    assert errors(validator_for_routing_key(SCHEMA, "telemetry.event.door"), message) == []


def _broken(routing_key: str, path: tuple[str, ...], value: object) -> dict[str, object]:
    message = copy.deepcopy(VALID_EXAMPLES[routing_key])
    target: dict[str, object] = message
    for key in path[:-1]:
        nested = target[key]
        assert isinstance(nested, dict)
        target = nested
    target[path[-1]] = value
    return message


BROKEN_CASES = [
    ("другой major версии", "telemetry.event.door", ("schema_version",), "2.0"),
    ("message_id не UUID", "telemetry.event.door", ("message_id",), "abc"),
    ("время не в UTC", "telemetry.event.door", ("recorded_at",), "2026-11-30T13:00:00+03:00"),
    ("отрицательный seq", "telemetry.event.door", ("seq",), -1),
    ("неизвестное состояние двери", "telemetry.event.door", ("payload", "state"), "ajar"),
    ("неизвестное состояние кнопки", "telemetry.event.panic_button", ("payload", "state"), "pressed"),
    ("неизвестный режим установки", "telemetry.reading.reefer", ("payload", "mode"), "eco"),
    ("широта вне диапазона", "telemetry.reading.temperature", ("lat",), 91),
    ("позиция без координат", "telemetry.reading.position", ("lat",), None),
]


@pytest.mark.parametrize(("case", "routing_key", "path", "value"), BROKEN_CASES, ids=[case[0] for case in BROKEN_CASES])
def test_broken_message_is_rejected(case: str, routing_key: str, path: tuple[str, ...], value: object) -> None:
    message = _broken(routing_key, path, value)
    assert errors(validator_for_routing_key(SCHEMA, routing_key), message), case


def test_fourth_compartment_is_rejected() -> None:
    # Модель заложена на 3 камеры (4.1.1).
    message = messages.temperature(_base(), {4: 5.0})
    assert errors(validator_for_routing_key(SCHEMA, "telemetry.reading.temperature"), message)


def test_missing_message_id_is_rejected() -> None:
    message = copy.deepcopy(VALID_EXAMPLES["telemetry.reading.temperature"])
    del message["message_id"]
    assert errors(validator_for_routing_key(SCHEMA, "telemetry.reading.temperature"), message)


def test_reefer_change_value_type_follows_field() -> None:
    # Для setpoint значение — целое и нужна камера; для mode — continuous/auto и камеры нет.
    validator = validator_for_routing_key(SCHEMA, "telemetry.event.reefer_change")
    bad_setpoint = _broken("telemetry.event.reefer_change", ("payload", "value"), "warm")
    mode_change = {
        **_base(),
        "payload": {"field": "mode", "compartment": None, "value": "auto", "previous_value": None},
    }
    mode_with_compartment = {**mode_change, "payload": {**mode_change["payload"], "compartment": 1}}
    assert errors(validator, bad_setpoint)
    assert errors(validator, mode_change) == []
    assert errors(validator, mode_with_compartment)


def test_rest_telemetry_page_wraps_messages() -> None:
    page = {"items": [{"routing_key": "telemetry.event.door", "message": VALID_EXAMPLES["telemetry.event.door"]}]}
    assert errors(validator_for(SCHEMA, "restTelemetryResponse"), {**page, "next_from_seq": None}) == []
