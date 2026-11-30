"""План проверки молчания: FR-8, FR-9, FR-10, FR-15, FR-16 (ТЗ 9, этап 5; ТЗ 10.1)."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.liveness.silence_plan import MAINTENANCE, plan_silence
from alert_hub.domain.liveness.snapshot import FR_8, FR_9, FR_10, AlertKey, SilenceSnapshot, UnitWatch, alert_key
from alert_hub.domain.liveness.thresholds import SilenceLadder, SilenceSubject, SilenceThreshold, TripContext
from alert_hub.domain.liveness.tracker_silence import DATA_RECEIVED, VALID_CLOCK_DATA
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import RecipientRole, Severity

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
LONG_AGO = NOW - timedelta(days=10)
TRIP = uuid4()


def _step(subject: SilenceSubject, context: TripContext, level: int, silence: timedelta) -> SilenceThreshold:
    role = RecipientRole.MANAGER if level else RecipientRole.DISPATCHER
    return SilenceThreshold(subject, context, level, silence, role)


LADDER = SilenceLadder(
    [
        _step(SilenceSubject.TRACKER, TripContext.IN_TRIP, 0, timedelta(minutes=30)),
        _step(SilenceSubject.TRACKER, TripContext.IN_TRIP, 1, timedelta(hours=2)),
        _step(SilenceSubject.TRACKER, TripContext.OFF_TRIP, 0, timedelta(days=1)),
        _step(SilenceSubject.SENSOR, TripContext.IN_TRIP, 0, timedelta(minutes=30)),
    ]
)


def _unit(**changes: object) -> UnitWatch:
    values: dict[str, object] = {"unit_id": "U-1", "monitoring_since": LONG_AGO, "trip_id": TRIP}
    values.update(changes)
    return UnitWatch(**values)  # type: ignore[arg-type]


def _alert(
    type_code: str, minutes_ago: int, status: AlertStatus = AlertStatus.NOTIFIED, sensor: str | None = None
) -> Alert:
    return Alert(uuid4(), type_code, f"{type_code}:U-1", Severity.MEDIUM, status,
                 NOW - timedelta(minutes=minutes_ago), 1, unit_id="U-1", sensor=sensor)  # fmt: skip


def _snapshot(
    units: tuple[UnitWatch, ...],
    seen: Mapping[str, Mapping[str, datetime]] | None = None,
    latest: Mapping[AlertKey, Alert] | None = None,
    opening_allowed: bool = True,
) -> SilenceSnapshot:
    return SilenceSnapshot(NOW, units, seen or {}, latest or {}, LADDER, opening_allowed)


def _seen(tracker_minutes: int, **sensors: int) -> dict[str, dict[str, datetime]]:
    values = {"tracker": NOW - timedelta(minutes=tracker_minutes)}
    values.update({name: NOW - timedelta(minutes=minutes) for name, minutes in sensors.items()})
    return {"U-1": values}


def test_silent_tracker_in_trip_opens_fr8_after_threshold() -> None:
    assert plan_silence(_snapshot((_unit(),), _seen(29))).openings == []
    plan = plan_silence(_snapshot((_unit(),), _seen(31)))
    assert [(item.subject, item.threshold.level) for item in plan.openings] == [(SilenceSubject.TRACKER, 0)]


def test_off_trip_uses_long_threshold() -> None:
    assert plan_silence(_snapshot((_unit(trip_id=None),), _seen(120))).openings == []
    assert len(plan_silence(_snapshot((_unit(trip_id=None),), _seen(25 * 60))).openings) == 1


def test_tracker_that_never_sent_data_is_monitored_from_registry_date() -> None:
    fresh = _unit(monitoring_since=NOW - timedelta(minutes=10))
    assert plan_silence(_snapshot((fresh,))).openings == []
    old = _unit(monitoring_since=NOW - timedelta(minutes=40))
    opening = plan_silence(_snapshot((old,))).openings[0]
    assert opening.silent_since == NOW - timedelta(minutes=40)


def test_no_openings_while_pft_link_is_lost_but_closing_still_works() -> None:
    # FR-15: обрыв связи с PFT не порождает лавину FR-8 по всем трекерам.
    units = tuple(_unit(unit_id=f"U-{number}") for number in range(50))
    assert plan_silence(_snapshot(units, opening_allowed=False)).openings == []
    open_alert = _alert(FR_8, 60)
    plan = plan_silence(_snapshot((_unit(),), _seen(1), {alert_key(FR_8, "U-1"): open_alert}, opening_allowed=False))
    assert [(item.alert, item.reason) for item in plan.resolutions] == [(open_alert, DATA_RECEIVED)]


def test_open_alert_rises_to_next_step_and_is_not_reopened() -> None:
    open_alert = _alert(FR_8, 100)
    plan = plan_silence(_snapshot((_unit(),), _seen(150), {alert_key(FR_8, "U-1"): open_alert}))
    assert plan.openings == []
    assert [(item.alert, item.threshold.role) for item in plan.level_ups] == [(open_alert, RecipientRole.MANAGER)]


def test_manually_closed_episode_is_not_reopened_until_new_silence() -> None:
    closed = _alert(FR_8, 20, AlertStatus.RESOLVED)
    assert plan_silence(_snapshot((_unit(),), _seen(60), {alert_key(FR_8, "U-1"): closed})).openings == []
    older = _alert(FR_8, 200, AlertStatus.RESOLVED)
    assert len(plan_silence(_snapshot((_unit(),), _seen(60), {alert_key(FR_8, "U-1"): older})).openings) == 1


def test_silent_sensor_of_online_tracker_opens_fr9() -> None:
    plan = plan_silence(_snapshot((_unit(),), _seen(1, t1=40, door=5)))
    assert [(item.subject, item.sensor) for item in plan.openings] == [(SilenceSubject.SENSOR, "t1")]


def test_sensors_are_not_blamed_when_whole_tracker_is_silent() -> None:
    plan = plan_silence(_snapshot((_unit(),), _seen(45, t1=90)))
    assert [item.subject for item in plan.openings] == [SilenceSubject.TRACKER]


def test_sensor_alert_closes_when_sensor_data_arrives() -> None:
    open_alert = _alert(FR_9, 10, sensor="t1")
    plan = plan_silence(_snapshot((_unit(),), _seen(1, t1=1), {alert_key(FR_9, "U-1", "t1"): open_alert}))
    assert [item.reason for item in plan.resolutions] == [DATA_RECEIVED]


def test_maintenance_skips_control_and_closes_open_silence_alerts() -> None:
    tracker_alert = _alert(FR_8, 60)
    sensor_alert = _alert(FR_9, 60, sensor="t1")
    latest = {alert_key(FR_8, "U-1"): tracker_alert, alert_key(FR_9, "U-1", "t1"): sensor_alert}
    plan = plan_silence(_snapshot((_unit(in_maintenance=True),), _seen(500, t1=900), latest))
    assert plan.openings == [] and plan.level_ups == []
    assert {(item.alert.type_code, item.reason) for item in plan.resolutions} == {
        (FR_8, MAINTENANCE),
        (FR_9, MAINTENANCE),
    }


def test_fr10_closes_after_valid_clock_data() -> None:
    open_alert = _alert(FR_10, 10)
    latest = {alert_key(FR_10, "U-1"): open_alert}
    assert plan_silence(_snapshot((_unit(),), _seen(20), latest)).resolutions == []
    plan = plan_silence(_snapshot((_unit(),), _seen(1), latest))
    assert [item.reason for item in plan.resolutions] == [VALID_CLOCK_DATA]
