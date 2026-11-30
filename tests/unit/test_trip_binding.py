"""Привязка показаний к рейсу и заданию, перецепка, ход заданий, геозоны (ТЗ 5.7; AGENTS 4, пп. 4, 8, 20)."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

from alert_hub.domain.binding.geo import circle_polygon, distance_m, is_inside
from alert_hub.domain.binding.leg_progress import LegProgress, leg_progress
from alert_hub.domain.binding.order_cancellation import cancel_order_legs
from alert_hub.domain.binding.trip_binding import LegWindow, bind, leg_windows, period_at
from alert_hub.domain.binding.unit_periods import close_unit_periods, next_unit_periods
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.trip import LEG_CANCELLED, TRIP_CANCELLED, GeoPoint, TripUnitPeriod
from alert_hub.domain.models.trip_event import OrderCancellation
from helpers.rules_builders import LOADING, ON_THE_ROAD, TRIP_START, UNIT, UNLOADING, at, geofence, leg, trip


def test_distance_between_minsk_and_gomel_is_about_280_km() -> None:
    assert 270_000 < distance_m(LOADING, UNLOADING) < 290_000


def test_geofence_border_counts_as_inside() -> None:
    zone = geofence(GeofenceKind.UNLOADING, UNLOADING, radius_m=300)
    north = GeoPoint(UNLOADING.lat + 299 / 111_195, UNLOADING.lon)
    far = GeoPoint(UNLOADING.lat + 301 / 111_195, UNLOADING.lon)
    assert is_inside(zone, north)
    assert not is_inside(zone, far)


def test_circle_polygon_vertices_lie_on_the_circle() -> None:
    polygon = circle_polygon(LOADING, 300, 16)
    assert len(polygon) == 16
    assert all(abs(distance_m(LOADING, vertex) - 300) < 1 for vertex in polygon)


def test_period_bounds_are_from_inclusive_to_exclusive() -> None:
    periods = (TripUnitPeriod(UNIT, at(0), at(10)),)
    assert period_at(periods, UNIT, at(0)) is not None
    assert period_at(periods, UNIT, at(10)) is None
    assert period_at(periods, UNIT, at(-1)) is None
    assert period_at(periods, "OTHER", at(5)) is None


def test_bind_picks_first_unfinished_leg_and_limits_window() -> None:
    first = leg(sequence=1, completed_at=at(30))
    second = leg(sequence=2, tms_leg_id="880002")
    trip_ = trip(second, first)
    before = bind(trip_, UNIT, at(10))
    after = bind(trip_, UNIT, at(40))
    assert before is not None and before.leg == first and before.window_to == at(30)
    assert after is not None and after.leg == second and after.window_from == at(30)


def test_bind_skips_cancelled_and_returns_no_leg_after_all_done() -> None:
    cancelled = leg(sequence=1, status=LEG_CANCELLED)
    done = leg(sequence=2, completed_at=at(5))
    binding = bind(trip(cancelled, done), UNIT, at(10))
    assert binding is not None
    assert binding.leg is None
    assert binding.window_from == at(5)


def test_bind_outside_unit_period_is_none() -> None:
    assert bind(trip(), UNIT, TRIP_START - timedelta(seconds=1)) is None
    assert bind(trip(), "OTHER", at(0)) is None


def test_recoupling_closes_old_period_and_opens_new() -> None:
    periods = (TripUnitPeriod("U1", TRIP_START, None),)
    assert next_unit_periods(periods, "U1", at(0)) == periods
    changed = next_unit_periods(periods, "U2", at(0))
    assert changed == (TripUnitPeriod("U1", TRIP_START, at(0)), TripUnitPeriod("U2", at(0), None))
    assert next_unit_periods(periods, None, at(0)) == (TripUnitPeriod("U1", TRIP_START, at(0)),)


def test_closing_period_never_ends_before_it_starts() -> None:
    closed = close_unit_periods((TripUnitPeriod("U1", at(10), None),), at(0))
    assert closed[0].valid_to is not None and closed[0].valid_to > at(10)


def test_leg_completes_only_after_entering_and_leaving_unloading() -> None:
    task = leg()
    assert leg_progress(task, ON_THE_ROAD, at(0)) is None
    entered = leg_progress(task, UNLOADING, at(10))
    assert entered == LegProgress(task.id, unloading_entered_at=at(10))
    inside = replace(task, unloading_entered_at=at(10))
    assert leg_progress(inside, UNLOADING, at(20)) is None
    assert leg_progress(inside, ON_THE_ROAD, at(5)) is None  # опоздавшее показание задание не завершает
    left = leg_progress(inside, ON_THE_ROAD, at(30))
    assert left == LegProgress(task.id, unloading_entered_at=at(10), completed_at=at(30))
    assert leg_progress(replace(inside, completed_at=at(30)), UNLOADING, at(40)) is None


def test_leg_without_unloading_point_has_no_progress() -> None:
    assert leg_progress(leg(geofences=()), UNLOADING, at(0)) is None


def test_cancelling_one_order_keeps_trip_open() -> None:
    first, second = leg(tms_order_id="A"), leg(id=uuid4(), tms_order_id="B", sequence=2)
    result = cancel_order_legs(trip(first, second), OrderCancellation("A", at(0)))
    assert [item.status for item in result.legs] == [LEG_CANCELLED, "pending"]
    assert result.status == "open"


def test_cancelling_all_orders_cancels_trip_and_closes_periods() -> None:
    result = cancel_order_legs(trip(leg(tms_order_id="A")), OrderCancellation("A", at(0)))
    assert result.status == TRIP_CANCELLED
    assert result.unit_periods[0].valid_to == at(0)


def test_leg_windows_split_period_by_completed_legs() -> None:
    first = leg(sequence=1, completed_at=at(30))
    second = leg(sequence=2, tms_leg_id="880002", completed_at=at(50))
    cancelled = leg(sequence=3, tms_leg_id="880003", status=LEG_CANCELLED)
    period = TripUnitPeriod(UNIT, TRIP_START, None)
    assert leg_windows(trip(first, second, cancelled), period) == [
        LegWindow(TRIP_START, at(30)),
        LegWindow(at(30), at(50)),
        LegWindow(at(50), None),  # все задания позади — остаток периода без задания
    ]
    assert leg_windows(trip(first, leg(sequence=2)), period) == [LegWindow(TRIP_START, at(30)), LegWindow(at(30), None)]


def test_leg_windows_respect_closed_period() -> None:
    period = TripUnitPeriod(UNIT, TRIP_START, at(10))
    assert leg_windows(trip(leg(completed_at=at(30))), period) == [LegWindow(TRIP_START, at(10))]
