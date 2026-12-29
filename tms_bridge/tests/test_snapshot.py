"""Рейс TMS → снимок контракта: пояс, прицеп, камеры, точки, сотрудники (D-13, D-14)."""

from typing import Any
from zoneinfo import ZoneInfo

import pytest

from tms_bridge.snapshot import build_snapshot
from tms_bridge.tms_rows import TripState, group_trips
from tms_data import EMPLOYEES, START, trip_row

MINSK = ZoneInfo("Europe/Minsk")


def _snapshot(*rows: dict[str, Any]) -> dict[str, Any]:
    [trip] = group_trips(rows)
    return build_snapshot(trip, EMPLOYEES, MINSK)


def _leg(**changes: Any) -> dict[str, Any]:
    leg: dict[str, Any] = _snapshot(trip_row(**changes))["legs"][0]
    return leg


def test_minsk_time_becomes_utc() -> None:
    snapshot = _snapshot(trip_row())
    assert snapshot["planned_start"] == "2026-12-29T05:00:00.000000Z"
    assert snapshot["planned_end"] == snapshot["legs"][0]["planned_unloading_at"] == "2026-12-30T05:00:00.000000Z"


def test_trip_without_trailer_and_orders() -> None:
    snapshot = _snapshot(trip_row(TRAILER_ID=None, LEG_ID=None, ORDER_ID=None, MANAGER_ID=None))
    assert (snapshot["trailer"], snapshot["legs"], snapshot["planned_end"]) == (None, [], None)


@pytest.mark.parametrize(("mode", "is_reefer"), [(1, False), (0, True), (None, True), (2, True), (3, True)])
def test_only_mode_none_is_cargo_without_temperature(mode: int | None, is_reefer: bool) -> None:
    assert _leg(REEFER_MODE=mode)["is_reefer"] is is_reefer


def test_second_compartment_appears_only_when_filled() -> None:
    assert [item["compartment"] for item in _leg()["compartments"]] == [1]
    assert [item["compartment"] for item in _leg(SETPOINT_2=-18)["compartments"]] == [1, 2]


def test_fractional_range_is_narrowed_to_whole_degrees() -> None:
    [compartment] = _leg(TEMP_MIN_1=1.5, TEMP_MAX_1=6.5)["compartments"]
    assert (compartment["temp_min"], compartment["temp_max"]) == (2, 6)


@pytest.mark.parametrize(
    ("low", "high", "expected"), [(2.2, 2.8, (2, 3)), (-18.7, -18.2, (-19, -18)), (2.5, 3.5, (3, 3)), (2, 2, (2, 2))]
)
def test_narrow_range_is_never_reversed(low: float, high: float, expected: tuple[int, int]) -> None:
    [compartment] = _leg(TEMP_MIN_1=low, TEMP_MAX_1=high)["compartments"]
    assert (compartment["temp_min"], compartment["temp_max"]) == expected


@pytest.mark.parametrize("changes", [{"LOADING_LAT": 0}, {"LOADING_LON": None}, {"LOADING_LAT": 539.0}])
def test_empty_or_impossible_coordinates_are_missing(changes: dict[str, Any]) -> None:
    point = _leg(**changes)["loading_point"]
    assert (point["tms_point_id"], point["lat"], point["lon"]) == ("1", None, None)


def test_unselected_point_is_null_and_empty_radius_is_missing() -> None:
    assert _leg(UNLOADING_POINT_ID=None)["unloading_point"] is None
    assert _leg(UNLOADING_RADIUS=0)["unloading_point"]["radius_m"] is None


def test_orders_go_in_the_order_they_were_added() -> None:
    snapshot = _snapshot(trip_row(LEG_ID=902, ORDER_ID=502), trip_row(LEG_ID=901, ORDER_ID=501))
    assert [(leg["tms_order_id"], leg["sequence"]) for leg in snapshot["legs"]] == [("501", 1), ("502", 2)]


def test_dismissed_employee_is_not_sent_and_manager_is_not_repeated() -> None:
    snapshot = _snapshot(trip_row(DRIVER2_ID=99), trip_row(LEG_ID=901, ORDER_ID=501))
    people = [(item["role"], item["tms_employee_id"], item["tabn"]) for item in snapshot["employees"]]
    assert people == [("driver", "10", "1010"), ("manager", "20", "1020")]


@pytest.mark.parametrize(
    ("changes", "state"),
    [
        ({}, TripState.OPEN),
        ({"DATE_END": START}, TripState.CLOSED),
        ({"WAYBILL_STATUS": 4}, TripState.CLOSED),
        ({"WAYBILL_STATUS": 1}, TripState.CANCELLED),
        ({"WAYBILL_STATUS": 5}, TripState.CANCELLED),
    ],
)
def test_trip_state_by_waybill(changes: dict[str, Any], state: TripState) -> None:
    [trip] = group_trips([trip_row(**changes)])
    assert trip.state is state
