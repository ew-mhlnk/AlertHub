"""REST-ответы заглушки PFT соответствуют контракту (5.1, п. 6): по ним этап 1 строит GapRecovery и Reconciler."""

from datetime import UTC, datetime

from helpers.contracts import errors, validator_for, validator_for_routing_key
from pft_mock import app as pft_app

SCHEMA = "pft-telemetry.schema.json"


async def test_units_registry_matches_contract() -> None:
    assert errors(validator_for(SCHEMA, "restUnitsResponse"), await pft_app.list_units()) == []


async def test_units_state_and_telemetry_page_match_contract() -> None:
    unit = pft_app.UNITS["PFT-1001"]
    for minute in range(3):
        unit.next_temperature(datetime(2026, 11, 30, 10, minute, tzinfo=UTC))
    state = await pft_app.units_state()
    page = await pft_app.unit_telemetry("PFT-1001", from_seq=unit.last_seq - 1, limit=1)
    assert errors(validator_for(SCHEMA, "restUnitsStateResponse"), state) == []
    assert errors(validator_for(SCHEMA, "restTelemetryResponse"), page) == []
    assert page["next_from_seq"] == unit.last_seq


async def test_simulated_seq_grows_by_one_and_messages_are_valid() -> None:
    unit = pft_app.UNITS["PFT-1002"]
    first_key, first = unit.next_temperature(datetime(2026, 11, 30, 10, 0, tzinfo=UTC))
    _, second = unit.next_temperature(datetime(2026, 11, 30, 10, 1, tzinfo=UTC))
    assert second["seq"] == first["seq"] + 1  # type: ignore[operator]
    assert errors(validator_for_routing_key(SCHEMA, first_key), first) == []
