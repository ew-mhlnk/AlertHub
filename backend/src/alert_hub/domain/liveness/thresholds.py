"""Пороги молчания из справочника liveness_thresholds: в рейсе и вне рейса, по ступеням (FR-8, FR-9, FR-11; ТЗ 10.1)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from alert_hub.domain.models.enums import RecipientRole


class TripContext(StrEnum):
    """Где сейчас трекер: в рейсе (короткие пороги) или вне рейса (длинные), ТЗ 10.1."""

    IN_TRIP = "in_trip"
    OFF_TRIP = "off_trip"


class SilenceSubject(StrEnum):
    """Что молчит: трекер целиком (FR-8) или отдельный датчик температуры/двери (FR-9)."""

    TRACKER = "tracker"
    SENSOR = "sensor"


@dataclass(frozen=True, slots=True)
class SilenceThreshold:
    """Ступень лестницы: при молчании не короче silence подключается роль role (ступень 0 открывает алерт)."""

    subject: SilenceSubject
    context: TripContext
    level: int
    silence: timedelta
    role: RecipientRole


class SilenceLadder:
    """Все ступени справочника. Нет ни одной ступени для (subject, context) — этот случай не контролируется."""

    def __init__(self, thresholds: Iterable[SilenceThreshold]) -> None:
        self._steps: dict[tuple[SilenceSubject, TripContext], tuple[SilenceThreshold, ...]] = {}
        for threshold in sorted(thresholds, key=lambda item: item.level):
            key = (threshold.subject, threshold.context)
            self._steps[key] = (*self._steps.get(key, ()), threshold)

    def first(self, subject: SilenceSubject, context: TripContext) -> SilenceThreshold | None:
        """Ступень, с которой открывается алерт, или None — контроль выключен справочником."""
        steps = self._steps.get((subject, context), ())
        return steps[0] if steps else None

    def reached(self, subject: SilenceSubject, context: TripContext, silence: timedelta) -> SilenceThreshold | None:
        """Самая высокая ступень, до которой дошло молчание, или None — порог открытия ещё не пройден."""
        reached: SilenceThreshold | None = None
        for step in self._steps.get((subject, context), ()):
            if silence < step.silence:
                break
            reached = step
        return reached
