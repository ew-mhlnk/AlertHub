"""Норма для графика доказательств: диапазон FR-1, setpoint с допуском FR-1a, у остальных нормы нет (4.1.1)."""

from alert_hub.domain.models.alert import CriteriaSnapshot
from alert_hub.domain.rules.evidence_norm import EvidenceMetric, EvidenceNorm, evidence_norm
from alert_hub.domain.rules.fr01_temperature import TemperatureRule
from alert_hub.domain.rules.fr01a_setpoint import SetpointRule
from alert_hub.domain.rules.fr02_door import DoorRule

CRITERIA = CriteriaSnapshot(temp_min=2, temp_max=6, setpoint=4)


def test_temperature_norm_is_order_range() -> None:
    expected = EvidenceNorm(EvidenceMetric.TEMPERATURE, 2, 6, 4)
    assert evidence_norm(TemperatureRule.signals, CRITERIA, default_tolerance=1) == expected


def test_setpoint_norm_uses_order_tolerance_or_directory_default() -> None:
    default = evidence_norm(SetpointRule.signals, CRITERIA, default_tolerance=1)
    assert default == EvidenceNorm(EvidenceMetric.SETPOINT, 3, 5, 4)
    exact = CriteriaSnapshot(setpoint=4, setpoint_tolerance=0)
    assert evidence_norm(SetpointRule.signals, exact, default_tolerance=1) == EvidenceNorm(
        EvidenceMetric.SETPOINT, 4, 4, 4
    )


def test_no_norm_without_criteria_or_numeric_signal() -> None:
    assert evidence_norm(TemperatureRule.signals, CriteriaSnapshot(), default_tolerance=1) is None
    assert evidence_norm(DoorRule.signals, CRITERIA, default_tolerance=1) is None
