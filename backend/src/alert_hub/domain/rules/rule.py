"""Общий интерфейс правила контроля (ТЗ 3.2, 3.3). Новое правило — один новый класс и запись в справочнике.

Правило только оценивает каждое показание окна («нарушение», «пограничная зона», «норма»).
Длительность нарушения, гистерезис выхода и окно авто-закрытия считает общий движок (episodes.py),
поэтому все правила ведут себя одинаково и проверяются одинаковыми тестами (NFR-10).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.domain.binding.trip_binding import TripBinding
from alert_hub.domain.models.reading import Reading, Signal


class Verdict(StrEnum):
    """Оценка одного показания правилом.

    VIOLATION — нарушение. MARGIN — уже не нарушение, но ещё в полосе гистерезиса: начатое нарушение
    не продолжает, но и выходом из него не считается (глоссарий ТЗ, «Гистерезис»). NORMAL — норма.
    """

    VIOLATION = "violation"
    MARGIN = "margin"
    NORMAL = "normal"


@dataclass(frozen=True, slots=True)
class Subject:
    """Что именно нарушено: камера (FR-17) или датчик. Пусто — нарушение по рейсу или трекеру целиком."""

    compartment: int | None = None
    sensor: str | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    """Оценка показания: к какому объекту относится, когда записано (FR-12) и само показание (доказательство)."""

    subject: Subject
    verdict: Verdict
    reading: Reading

    @property
    def recorded_at(self) -> datetime:
        """Время на устройстве."""
        return self.reading.recorded_at


@dataclass(frozen=True, slots=True)
class RuleSettings:
    """Параметры правила из справочника AlertType (FR-11).

    trigger_delay_sec — N из FR-1/FR-1a: сколько нарушение должно длиться подряд.
    auto_resolve_window_sec — M: сколько показатель должен держаться в норме для авто-закрытия.
    hysteresis — ширина полосы гистерезиса в единицах показания (°C для FR-1).
    setpoint_tolerance — допуск setpoint по умолчанию, если в задании рейса его нет (FR-1a).
    """

    trigger_delay_sec: int
    auto_resolve_window_sec: int
    hysteresis: float = 0.0
    setpoint_tolerance: int = 0


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Всё, что нужно правилу: окно показаний по recorded_at (FR-12) и привязка к рейсу (если трекер в рейсе)."""

    unit_id: str
    readings: Sequence[Reading]
    settings: RuleSettings
    binding: TripBinding | None = None


@dataclass(frozen=True, slots=True)
class Episode:
    """Одно подтверждённое нарушение.

    started_at — первое показание нарушения; confirmed_at — показание, на котором длительность
    достигла N (момент срабатывания); confirmed_by — его message_id; cleared_at — показание,
    на котором норма продержалась M (None — нарушение продолжается).
    """

    started_at: datetime
    confirmed_at: datetime
    confirmed_by: UUID
    cleared_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RuleDecision:
    """Итог правила по одному объекту.

    episode — последнее подтверждённое нарушение в окне (None — нарушений не было).
    cleared_at — когда показатель продержался в норме M после последнего не-нормального показания
    (для авто-закрытия уже открытого алерта, даже если начало нарушения за пределами окна).
    observations — оценки показаний объекта по порядку: из них берутся доказательства (AGENTS 4, п. 16).
    """

    subject: Subject
    episode: Episode | None
    cleared_at: datetime | None
    observations: tuple[Observation, ...]


class Rule(Protocol):
    """Правило контроля. code совпадает с AlertType.code в справочнике (например FR-1)."""

    @property
    def code(self) -> str:
        """Код типа алерта, который создаёт правило."""
        ...

    @property
    def signals(self) -> frozenset[Signal]:
        """Какие показания читает правило: по ним выбирается окно и решается, запускать ли его."""
        ...

    @property
    def requires_trip(self) -> bool:
        """True — правилу нужны критерии задания рейса; вне рейса оно не проверяется."""
        ...

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценивает каждое показание окна."""
        ...
