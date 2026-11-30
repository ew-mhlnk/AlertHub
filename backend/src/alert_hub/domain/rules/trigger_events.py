"""Оценка событий «сработало / сброшено» тревожной кнопки и сигнализации груза (ТЗ 4.1, 5.2)."""

from collections.abc import Sequence

from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.rules.rule import Observation, Subject, Verdict

TRIGGERED = "triggered"


def trigger_observations(readings: Sequence[Reading], signal: Signal) -> list[Observation]:
    """triggered — нарушение с первого события, reset — норма.

    Сброс не закрывает алерт сам: у FR-3 и FR-4 в справочнике auto_resolvable = false, закрывают люди.
    Сброс нужен, чтобы следующее нажатие после него считалось новым срабатыванием (запись в журнал, FR-14).
    """
    observations = []
    for reading in readings:
        if reading.signal is not signal:
            continue
        verdict = Verdict.VIOLATION if reading.state_value == TRIGGERED else Verdict.NORMAL
        observations.append(Observation(Subject(), verdict, reading))
    return observations
