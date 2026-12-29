"""Норма, с которой сравнивается показание на графике алерта: диапазон заказа или setpoint с допуском (4.1.1)."""

from dataclasses import dataclass
from enum import StrEnum

from alert_hub.domain.models.alert import CriteriaSnapshot
from alert_hub.domain.models.reading import Signal


class EvidenceMetric(StrEnum):
    """Что измерено в доказательствах алерта."""

    TEMPERATURE = "temperature"
    SETPOINT = "setpoint"


@dataclass(frozen=True, slots=True)
class EvidenceNorm:
    """Границы нормы включительно, °C, и setpoint из заказа."""

    metric: EvidenceMetric
    low: int
    high: int
    setpoint: int | None


def evidence_norm(
    signals: frozenset[Signal], criteria: CriteriaSnapshot, default_tolerance: int
) -> EvidenceNorm | None:
    """Норма по сигналам правила и критериям на момент срабатывания. None — у правила нет числовой нормы."""
    setpoint = criteria.setpoint
    if Signal.TEMPERATURE in signals and criteria.temp_min is not None and criteria.temp_max is not None:
        return EvidenceNorm(EvidenceMetric.TEMPERATURE, criteria.temp_min, criteria.temp_max, setpoint)
    if Signal.SETPOINT in signals and setpoint is not None:
        tolerance = default_tolerance if criteria.setpoint_tolerance is None else criteria.setpoint_tolerance
        return EvidenceNorm(EvidenceMetric.SETPOINT, setpoint - tolerance, setpoint + tolerance, setpoint)
    return None
