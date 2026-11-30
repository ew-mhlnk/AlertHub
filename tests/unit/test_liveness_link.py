"""Связь с PFT, пороги и режим обслуживания: чистая логика этапа 5 (FR-7, FR-11, FR-15, FR-16; AGENTS 4, п. 25)."""

from datetime import UTC, datetime, timedelta

import pytest

from alert_hub.domain.liveness.link import (
    PftLinkState,
    grace_after,
    heartbeat_time,
    is_fresh_heartbeat,
    is_link_lost,
    silence_opening_allowed,
)
from alert_hub.domain.liveness.maintenance import (
    InvalidMaintenanceError,
    MaintenanceRequest,
    validate_request,
)
from alert_hub.domain.liveness.thresholds import SilenceLadder, SilenceSubject, SilenceThreshold, TripContext
from alert_hub.domain.models.enums import RecipientRole

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
TIMEOUT = timedelta(minutes=2)


def test_link_is_lost_only_after_full_timeout() -> None:
    state = PftLinkState(NOW - timedelta(seconds=119), NOW - timedelta(days=1))
    assert not is_link_lost(state, NOW, TIMEOUT)
    assert is_link_lost(PftLinkState(NOW - timedelta(seconds=121), NOW - timedelta(days=1)), NOW, TIMEOUT)


def test_link_is_not_lost_right_after_own_start_even_with_stale_heartbeat() -> None:
    # Alert Hub сам лежал час: старое время heartbeat не должно сразу дать FR-7.
    state = PftLinkState(NOW - timedelta(hours=1), NOW - timedelta(seconds=30))
    assert not is_link_lost(state, NOW, TIMEOUT)
    assert is_link_lost(state, NOW + timedelta(minutes=2), TIMEOUT)


def test_link_without_any_heartbeat_is_lost_after_timeout_from_start() -> None:
    state = PftLinkState(None, NOW - timedelta(minutes=3))
    assert is_link_lost(state, NOW, TIMEOUT)


def test_stale_heartbeat_from_queue_is_not_fresh() -> None:
    assert is_fresh_heartbeat(NOW - timedelta(seconds=30), NOW, TIMEOUT)
    assert not is_fresh_heartbeat(NOW - timedelta(minutes=5), NOW, TIMEOUT)


def test_heartbeat_from_future_is_counted_at_receive_time() -> None:
    assert heartbeat_time(NOW + timedelta(hours=1), NOW) == NOW
    assert heartbeat_time(NOW - timedelta(seconds=5), NOW) == NOW - timedelta(seconds=5)


def test_silence_alerts_are_suppressed_while_link_lost_and_during_grace() -> None:
    state = PftLinkState(NOW, NOW - timedelta(days=1), silence_grace_until=NOW + timedelta(minutes=1))
    assert not silence_opening_allowed(state, link_lost=True, now=NOW + timedelta(hours=1))
    assert not silence_opening_allowed(state, link_lost=False, now=NOW)
    assert silence_opening_allowed(state, link_lost=False, now=NOW + timedelta(minutes=1))
    assert silence_opening_allowed(PftLinkState(NOW, NOW), link_lost=False, now=NOW)


def test_grace_is_extended_but_never_shortened() -> None:
    grace = timedelta(minutes=10)
    assert grace_after(None, NOW, grace) == NOW + grace
    assert grace_after(NOW + timedelta(hours=1), NOW, grace) == NOW + timedelta(hours=1)
    assert grace_after(NOW + timedelta(minutes=1), NOW, grace) == NOW + grace


def _ladder() -> SilenceLadder:
    def step(level: int, minutes: int, role: RecipientRole) -> SilenceThreshold:
        return SilenceThreshold(SilenceSubject.TRACKER, TripContext.IN_TRIP, level, timedelta(minutes=minutes), role)

    # Порядок строк справочника не важен: лестница сортирует по ступеням.
    return SilenceLadder([step(1, 120, RecipientRole.MANAGER), step(0, 30, RecipientRole.DISPATCHER)])


def test_ladder_returns_highest_reached_step() -> None:
    ladder = _ladder()
    tracker, in_trip = SilenceSubject.TRACKER, TripContext.IN_TRIP
    first = ladder.first(tracker, in_trip)
    assert first is not None and first.level == 0
    assert ladder.reached(tracker, in_trip, timedelta(minutes=29)) is None
    reached = ladder.reached(tracker, in_trip, timedelta(minutes=30))
    assert reached is not None and reached.role is RecipientRole.DISPATCHER
    reached = ladder.reached(tracker, in_trip, timedelta(hours=5))
    assert reached is not None and reached.level == 1


def test_ladder_without_rows_switches_control_off() -> None:
    ladder = _ladder()
    assert ladder.first(SilenceSubject.SENSOR, TripContext.OFF_TRIP) is None
    assert ladder.reached(SilenceSubject.SENSOR, TripContext.OFF_TRIP, timedelta(days=30)) is None


@pytest.mark.parametrize(
    ("enabled", "reason", "until"),
    [
        (True, "  ", None),
        (False, "ремонт", NOW + timedelta(days=1)),
        (True, "ремонт", NOW),
    ],
)
def test_contradictory_maintenance_request_is_rejected(enabled: bool, reason: str, until: datetime | None) -> None:
    with pytest.raises(InvalidMaintenanceError):
        validate_request(MaintenanceRequest("U-1", enabled, reason, until), NOW)


def test_valid_maintenance_requests_pass() -> None:
    validate_request(MaintenanceRequest("U-1", True, "ремонт", NOW + timedelta(days=1)), NOW)
    validate_request(MaintenanceRequest("U-1", False, "вернули на линию"), NOW)
