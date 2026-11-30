"""Общий интерфейс правила контроля (ТЗ 3.2, 3.3). Новое правило — один новый класс и запись в справочнике."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from alert_hub.domain.models.reading import Reading
from alert_hub.domain.models.trip import Trip, TripLeg


class RuleDecisionKind(StrEnum):
    """Что правило решило по окну показаний."""

    NO_VIOLATION = "no_violation"
    VIOLATION = "violation"
    BACK_TO_NORMAL = "back_to_normal"


@dataclass(frozen=True, slots=True)
class RuleSettings:
    """Параметры правила из справочника AlertType (FR-11): задержка, окно авто-закрытия, гистерезис."""

    trigger_delay_sec: int
    auto_resolve_window_sec: int
    hysteresis: float = 0.0


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Всё, что нужно правилу: показания по recorded_at (FR-12), рейс и задание (если трекер в рейсе)."""

    unit_id: str
    readings: Sequence[Reading]
    settings: RuleSettings
    evaluated_at: datetime
    trip: Trip | None = None
    leg: TripLeg | None = None


@dataclass(frozen=True, slots=True)
class RuleDecision:
    """Результат правила. compartment и sensor входят в ключ дедупликации (FR-17, AGENTS 4, п. 1)."""

    kind: RuleDecisionKind
    violation_started_at: datetime | None = None
    compartment: int | None = None
    sensor: str | None = None
    evidence: tuple[Reading, ...] = ()


class Rule(Protocol):
    """Правило контроля. code совпадает с AlertType.code в справочнике (например FR-1)."""

    @property
    def code(self) -> str:
        """Код типа алерта, который создаёт правило."""
        ...

    def evaluate(self, context: RuleContext) -> Sequence[RuleDecision]:
        """Проверяет окно показаний и возвращает решения (по одному на камеру или датчик)."""
        ...
