"""Общий движок правил: длительность нарушения, гистерезис и окно авто-закрытия (FR-1, FR-12, FR-13; глоссарий ТЗ).

Движок получает оценки показаний, упорядоченные по recorded_at, а не по порядку прихода (FR-12).
Поэтому дозапрошенные seq 103–104 правильно встают между 102 и 105, даже если пришли после 105
(AGENTS 4, п. 6), а повторный прогон по тем же данным даёт тот же результат.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from alert_hub.domain.rules.rule import (
    Episode,
    Observation,
    Rule,
    RuleContext,
    RuleDecision,
    RuleSettings,
    Subject,
    Verdict,
)


def evaluate(rule: Rule, context: RuleContext) -> tuple[RuleDecision, ...]:
    """Прогоняет правило по окну и возвращает решение по каждому объекту (камере, датчику)."""
    by_subject: dict[Subject, list[Observation]] = {}
    for observation in rule.observe(context):
        by_subject.setdefault(observation.subject, []).append(observation)
    decisions = []
    for subject, observations in by_subject.items():
        ordered = tuple(sorted(observations, key=lambda item: item.recorded_at))
        decisions.append(_decide(subject, ordered, context.settings))
    return tuple(decisions)


def _decide(subject: Subject, observations: tuple[Observation, ...], settings: RuleSettings) -> RuleDecision:
    delay = timedelta(seconds=settings.trigger_delay_sec)
    window = timedelta(seconds=settings.auto_resolve_window_sec)
    return RuleDecision(
        subject=subject,
        episode=latest_episode(observations, delay, window),
        cleared_at=trailing_cleared_at(observations, window),
        observations=observations,
    )


def latest_episode(observations: Sequence[Observation], delay: timedelta, window: timedelta) -> Episode | None:
    """Последнее подтверждённое нарушение.

    Вход: нарушение длится подряд не меньше delay (граница включительно; delay = 0 — с первого показания).
    Любое показание не-нарушения до подтверждения обрывает отсчёт. Выход из подтверждённого нарушения —
    только нормой (не полосой гистерезиса), державшейся не меньше window.
    """
    episode: Episode | None = None
    run_start: datetime | None = None
    normal_since: datetime | None = None
    for observation in observations:
        at = observation.recorded_at
        if episode is not None and episode.cleared_at is None:
            normal_since = _next_normal_since(normal_since, observation)
            if normal_since is not None and at - normal_since >= window:
                episode = replace(episode, cleared_at=at)
            continue
        run_start = _next_run_start(run_start, observation)
        if run_start is not None and at - run_start >= delay:
            episode = Episode(started_at=run_start, confirmed_at=at, confirmed_by=observation.reading.message_id)
            run_start, normal_since = None, None
    return episode


def trailing_cleared_at(observations: Sequence[Observation], window: timedelta) -> datetime | None:
    """Когда показатель продержался в норме window после последнего не-нормального показания.

    None — последнее показание не норма или норма держится меньше window.
    """
    normal_since: datetime | None = None
    cleared_at: datetime | None = None
    for observation in observations:
        normal_since = _next_normal_since(normal_since, observation)
        if normal_since is None:
            cleared_at = None
        elif cleared_at is None and observation.recorded_at - normal_since >= window:
            cleared_at = observation.recorded_at
    return cleared_at


def _next_run_start(run_start: datetime | None, observation: Observation) -> datetime | None:
    if observation.verdict is not Verdict.VIOLATION:
        return None
    return run_start if run_start is not None else observation.recorded_at


def _next_normal_since(normal_since: datetime | None, observation: Observation) -> datetime | None:
    # Полоса гистерезиса и новое нарушение сбрасывают окно авто-закрытия: показатель ещё не вернулся в норму.
    if observation.verdict is not Verdict.NORMAL:
        return None
    return normal_since if normal_since is not None else observation.recorded_at
