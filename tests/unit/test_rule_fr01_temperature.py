"""FR-1: температура камеры вне диапазона дольше N, выход с гистерезисом, сравнение без округления (NFR-10; D-4)."""

from dataclasses import replace

from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr01_temperature import TemperatureRule
from alert_hub.domain.rules.rule import RuleDecision, Subject
from helpers.rules_builders import at, binding, context, leg, settings, temperatures

RULE = TemperatureRule()
SETTINGS = settings(10, 10, hysteresis=1)


def _decide(values: dict[float, float], compartment: int = 1) -> RuleDecision:
    [decision] = evaluate(RULE, context(temperatures(compartment, values), SETTINGS, binding()))
    return decision


def test_fires_after_ten_minutes_out_of_range() -> None:
    decision = _decide({0: 7.0, 1: 7.5, 6: 8.0, 11: 7.9})
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(11)
    assert decision.subject == Subject(compartment=1)


def test_does_not_fire_inside_range() -> None:
    assert _decide({0: 2.0, 10: 6.0, 20: 4.0}).episode is None


def test_boundary_value_equal_to_max_is_normal() -> None:
    assert _decide({0: 6.0, 15: 6.0}).episode is None


def test_raw_value_is_compared_without_rounding() -> None:
    # 6,4 °C при temp_max = 6 округлилось бы до 6 и спрятало нарушение (AGENTS 4, п. 15).
    assert _decide({0: 6.4, 10: 6.4}).episode is not None


def test_below_min_is_violation_too() -> None:
    assert _decide({0: 1.9, 10: 1.5}).episode is not None


def test_hysteresis_band_keeps_alert_open_and_clear_value_closes_it() -> None:
    in_band = _decide({0: 7.0, 10: 7.0, 12: 5.5, 30: 5.5})
    assert in_band.cleared_at is None
    cleared = _decide({0: 7.0, 10: 7.0, 12: 5.0, 22: 4.5})
    assert cleared.cleared_at == at(22)


def test_late_data_inside_past_makes_cleared_episode() -> None:
    # Всё нарушение уже в прошлом к моменту, когда пришли данные: эпизод сразу с cleared_at (FR-13).
    decision = _decide({30: 4.0, 0: 7.0, 10: 7.0, 20: 4.0})
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(30)


def test_each_compartment_is_a_separate_subject() -> None:
    readings = temperatures(1, {0: 7.0, 10: 7.0}) + temperatures(2, {0: -15.0, 10: -15.0})
    decisions = evaluate(RULE, context(readings, SETTINGS, binding()))
    assert {decision.subject.compartment for decision in decisions if decision.episode} == {1, 2}


def test_compartment_not_in_order_and_non_reefer_trip_are_ignored() -> None:
    assert evaluate(RULE, context(temperatures(3, {0: 30.0, 20: 30.0}), SETTINGS, binding())) == ()
    no_reefer = binding(leg(is_reefer=False))
    assert evaluate(RULE, context(temperatures(1, {0: 30.0, 20: 30.0}), SETTINGS, no_reefer)) == ()
    assert evaluate(RULE, context(temperatures(1, {0: 30.0, 20: 30.0}), SETTINGS, None)) == ()


def test_narrow_range_keeps_midpoint_normal() -> None:
    narrow = leg(criteria=(replace(leg().criteria[0], temp_min=4, temp_max=5),))
    readings = temperatures(1, {0: 6.0, 10: 6.0, 11: 4.5, 21: 4.5})
    [decision] = evaluate(RULE, context(readings, SETTINGS, binding(narrow)))
    assert decision.cleared_at == at(21)
