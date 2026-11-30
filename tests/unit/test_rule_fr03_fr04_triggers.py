"""FR-3 (тревожная кнопка) и FR-4 (сигнализация груза): срабатывание с первого события, и вне рейса тоже (NFR-10)."""

import pytest

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr03_panic_button import PanicButtonRule
from alert_hub.domain.rules.fr04_cargo_alarm import CargoAlarmRule
from alert_hub.domain.rules.rule import Rule
from helpers.rules_builders import at, binding, context, reading, settings

CASES = [(PanicButtonRule(), Signal.PANIC_BUTTON), (CargoAlarmRule(), Signal.CARGO_ALARM)]


@pytest.mark.parametrize(("rule", "signal"), CASES)
def test_triggered_fires_even_without_trip(rule: Rule, signal: Signal) -> None:
    assert not rule.requires_trip
    [decision] = evaluate(rule, context([reading(signal, 0, state_value="triggered")], settings(), None))
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(0)


@pytest.mark.parametrize(("rule", "signal"), CASES)
def test_reset_alone_does_not_fire(rule: Rule, signal: Signal) -> None:
    [decision] = evaluate(rule, context([reading(signal, 0, state_value="reset")], settings(), binding()))
    assert decision.episode is None


@pytest.mark.parametrize(("rule", "signal"), CASES)
def test_second_press_after_reset_is_new_episode(rule: Rule, signal: Signal) -> None:
    readings = [
        reading(signal, minute, state_value=state)
        for minute, state in ((0, "triggered"), (1, "reset"), (7, "triggered"))
    ]
    [decision] = evaluate(rule, context(readings, settings(), binding()))
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(7)


@pytest.mark.parametrize(("rule", "signal"), CASES)
def test_late_reset_marks_episode_cleared(rule: Rule, signal: Signal) -> None:
    readings = [reading(signal, 2, state_value="reset"), reading(signal, 0, state_value="triggered")]
    [decision] = evaluate(rule, context(readings, settings(), binding()))
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(2)


@pytest.mark.parametrize(("rule", "signal"), CASES)
def test_other_signals_are_ignored(rule: Rule, signal: Signal) -> None:
    other = Signal.CARGO_ALARM if signal is Signal.PANIC_BUTTON else Signal.PANIC_BUTTON
    assert evaluate(rule, context([reading(other, 0, state_value="triggered")], settings(), None)) == ()
