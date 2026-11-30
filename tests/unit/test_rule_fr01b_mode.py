"""FR-1b: режим установки не совпадает с заданием рейса (ТЗ 4.1.1; NFR-10)."""

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr01b_mode import ReeferModeRule
from alert_hub.domain.rules.rule import RuleDecision, Subject
from helpers.rules_builders import at, binding, context, leg, reading, settings

RULE = ReeferModeRule()
SETTINGS = settings(5, 0)


def _decide(modes: dict[float, str]) -> RuleDecision:
    readings = [reading(Signal.REEFER_MODE, minute, state_value=mode) for minute, mode in modes.items()]
    [decision] = evaluate(RULE, context(readings, SETTINGS, binding()))
    return decision


def test_fires_when_mode_differs_longer_than_delay() -> None:
    decision = _decide({0: "auto", 5: "auto"})
    assert decision.episode is not None
    assert decision.subject == Subject()


def test_matching_mode_does_not_fire() -> None:
    assert _decide({0: "continuous", 30: "continuous"}).episode is None


def test_shorter_than_delay_does_not_fire() -> None:
    assert _decide({0: "auto", 4: "auto", 5: "continuous"}).episode is None


def test_fixed_mode_clears() -> None:
    assert _decide({0: "auto", 5: "auto", 6: "continuous"}).cleared_at == at(6)


def test_late_fix_gives_cleared_episode() -> None:
    decision = _decide({9: "continuous", 0: "auto", 6: "auto"})
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(9)


def test_unknown_mode_code_disables_rule() -> None:
    readings = [reading(Signal.REEFER_MODE, 0, state_value="auto"), reading(Signal.REEFER_MODE, 10, state_value="auto")]
    assert evaluate(RULE, context(readings, SETTINGS, binding(leg(reefer_mode=None)))) == ()
