"""Общий движок правил: длительность N, гистерезис, окно авто-закрытия M, порядок по recorded_at (FR-1, FR-12)."""

from datetime import timedelta

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.episodes import evaluate, latest_episode, trailing_cleared_at
from alert_hub.domain.rules.fr01_temperature import TemperatureRule
from alert_hub.domain.rules.rule import Observation, Subject, Verdict
from helpers.rules_builders import at, binding, context, reading, settings, temperatures

V, M, N = Verdict.VIOLATION, Verdict.MARGIN, Verdict.NORMAL
TEN_MIN = timedelta(minutes=10)


def _series(*verdicts_by_minute: tuple[float, Verdict]) -> list[Observation]:
    return [
        Observation(Subject(), verdict, reading(Signal.TEMPERATURE, minute)) for minute, verdict in verdicts_by_minute
    ]


def test_violation_shorter_than_delay_does_not_fire() -> None:
    observations = _series((0, V), (5, V), (9, V), (10, N))
    assert latest_episode(observations, TEN_MIN, TEN_MIN) is None


def test_violation_exactly_delay_long_fires_on_that_reading() -> None:
    observations = _series((0, N), (1, V), (6, V), (11, V))
    episode = latest_episode(observations, TEN_MIN, TEN_MIN)
    assert episode is not None
    assert (episode.started_at, episode.confirmed_at, episode.cleared_at) == (at(1), at(11), None)
    assert episode.confirmed_by == observations[3].reading.message_id


def test_zero_delay_fires_on_first_violation() -> None:
    episode = latest_episode(_series((3, V)), timedelta(0), timedelta(0))
    assert episode is not None
    assert episode.confirmed_at == at(3)


def test_reading_back_in_range_restarts_the_count() -> None:
    observations = _series((0, V), (8, M), (9, V), (18, V))
    assert latest_episode(observations, TEN_MIN, TEN_MIN) is None


def test_hysteresis_band_does_not_end_violation() -> None:
    # После подтверждения полоса гистерезиса не считается нормой: окно M не начинается.
    observations = _series((0, V), (10, V), (12, M), (20, M), (25, M))
    episode = latest_episode(observations, TEN_MIN, TEN_MIN)
    assert episode is not None
    assert episode.cleared_at is None
    assert trailing_cleared_at(observations, TEN_MIN) is None


def test_normal_for_window_clears_violation() -> None:
    observations = _series((0, V), (10, V), (12, N), (17, N), (22, N))
    episode = latest_episode(observations, TEN_MIN, TEN_MIN)
    assert episode is not None
    assert episode.cleared_at == at(22)
    assert trailing_cleared_at(observations, TEN_MIN) == at(22)


def test_new_violation_during_clear_window_restarts_it() -> None:
    observations = _series((0, V), (10, V), (12, N), (18, V), (20, N), (29, N))
    episode = latest_episode(observations, TEN_MIN, TEN_MIN)
    assert episode is not None
    assert episode.cleared_at is None
    assert trailing_cleared_at(observations, TEN_MIN) is None


def test_second_violation_after_clearing_is_a_new_episode() -> None:
    observations = _series((0, V), (10, V), (11, N), (21, N), (30, V), (40, V))
    episode = latest_episode(observations, TEN_MIN, TEN_MIN)
    assert episode is not None
    assert (episode.started_at, episode.confirmed_at) == (at(30), at(40))


def test_late_readings_are_ordered_by_recorded_at() -> None:
    # seq 103–104 пришли после seq 105: движок всё равно видит их на своём месте (AGENTS 4, п. 6).
    arrived = temperatures(1, {0: 9.0, 20: 4.0, 5: 9.0, 10: 9.0})
    [decision] = evaluate(TemperatureRule(), context(arrived, settings(10, 10, hysteresis=1), binding()))
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(10)
    assert [item.recorded_at for item in decision.observations] == [at(0), at(5), at(10), at(20)]
