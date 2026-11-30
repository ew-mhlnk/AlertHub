"""FR-1a: setpoint отличается от заказа больше допуска дольше N (ТЗ 4.1.1; NFR-10)."""

from dataclasses import replace

from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.trip import TripLeg
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr01a_setpoint import SetpointRule
from alert_hub.domain.rules.rule import RuleDecision
from helpers.rules_builders import at, binding, context, leg, reading, settings

RULE = SetpointRule()
SETTINGS = settings(30, 0, setpoint_tolerance=1)


def _setpoints(values: dict[float, float], compartment: int = 1) -> list[Reading]:
    return [
        reading(Signal.SETPOINT, minute, compartment=compartment, numeric_value=value)
        for minute, value in values.items()
    ]


def _decide(values: dict[float, float], trip_leg: TripLeg | None = None) -> RuleDecision:
    [decision] = evaluate(RULE, context(_setpoints(values), SETTINGS, binding(trip_leg)))
    return decision


def test_fires_after_delay_when_setpoint_is_wrong() -> None:
    decision = _decide({0: 8, 30: 8})
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(30)


def test_driver_has_time_to_fix_setpoint_on_loading() -> None:
    assert _decide({0: 8, 20: 4, 40: 4}).episode is None


def test_tolerance_boundary_is_normal() -> None:
    assert _decide({0: 5, 40: 3}).episode is None
    assert _decide({0: 6, 40: 6}).episode is not None


def test_leg_tolerance_overrides_default() -> None:
    wide = leg(criteria=(replace(leg().criteria[0], setpoint_tolerance=3),))
    assert _decide({0: 7, 40: 7}, wide).episode is None


def test_corrected_setpoint_clears_immediately() -> None:
    decision = _decide({0: 8, 30: 8, 31: 4})
    assert decision.cleared_at == at(31)


def test_late_correction_gives_cleared_episode() -> None:
    decision = _decide({45: 4, 0: 8, 31: 8})
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(45)


def test_no_setpoint_in_order_is_not_checked() -> None:
    no_setpoint = leg(criteria=(replace(leg().criteria[0], setpoint=None),))
    assert evaluate(RULE, context(_setpoints({0: 8, 40: 8}), SETTINGS, binding(no_setpoint))) == ()
