"""REST-ответы заглушки PFT соответствуют контракту (5.1, п. 6): по ним этап 1 строит GapRecovery и Reconciler."""

from datetime import UTC, datetime

from helpers.contracts import errors, validator_for, validator_for_routing_key
from pft_mock import app as pft_app
from tms_mock import app as tms_app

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


async def test_tms_mock_documents_match_contract_and_cover_stage6_acceptance() -> None:
    # Этап 6: страховка прицепа просрочена (FR-5), у даты TSOTR водителя нет TVADOK.DAYEND (warn_days = null).
    response = await tms_app.documents(driver="1042", tractor="3001", trailer="4001")
    assert errors(validator_for("tms-documents.schema.json"), response) == []
    by_kind = {item["subject_kind"]: item for item in response["items"]}  # type: ignore[attr-defined]
    assert by_kind["driver"]["warn_days"] is None
    assert by_kind["trailer"]["valid_until"] < str(datetime.now(UTC).date())
    only_trailer = await tms_app.documents(trailer="4001")
    assert [item["subject_kind"] for item in only_trailer["items"]] == ["trailer"]  # type: ignore[attr-defined]
