"""Ключ дедупликации по шаблону справочника (FR-14, FR-17) и политика опоздавших алертов (FR-13, п. 7)."""

from dataclasses import replace

import pytest

from alert_hub.domain.alerts.dedup import DedupValues, is_episode_covered, render_dedup_key
from alert_hub.domain.alerts.errors import InvalidDedupTemplateError
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert, create_alert
from alert_hub.domain.alerts.late_policy import auto_closes_by_readings, closes_on_creation
from alert_hub.domain.alerts.lifecycle import apply_event
from alert_hub.domain.alerts.statuses import LatePolicy
from helpers.rules_builders import COMPARTMENT_KEY, TRIP_KEY, at, default_alert_types


def test_compartment_is_part_of_the_key() -> None:
    values = DedupValues(type_code="FR-1", trip_id="T-100", unit_id="U1", compartment=2)
    assert render_dedup_key(COMPARTMENT_KEY, values) == "FR-1:trip:T-100:c2"


def test_trip_key_falls_back_to_unit_outside_trip() -> None:
    assert render_dedup_key(TRIP_KEY, DedupValues("FR-3", trip_id="T-1", unit_id="U1")) == "FR-3:trip:T-1"
    assert render_dedup_key(TRIP_KEY, DedupValues("FR-3", unit_id="U1")) == "FR-3:unit:U1"


def test_template_without_values_raises() -> None:
    with pytest.raises(InvalidDedupTemplateError):
        render_dedup_key(COMPARTMENT_KEY, DedupValues("FR-1", unit_id="U1"))


def _alert(triggered_minute: float, resolved_minute: float | None):  # type: ignore[no-untyped-def]
    alert = create_alert(NewAlert(default_alert_types()["FR-1"], "k", at(triggered_minute), 0))
    if resolved_minute is None:
        return alert
    return apply_event(alert, AlertEvent.AUTO_RESOLVED, at(resolved_minute))


def test_episode_covered_by_open_or_overlapping_alert() -> None:
    assert not is_episode_covered(None, at(10))
    assert is_episode_covered(_alert(10, None), at(10))
    assert is_episode_covered(_alert(10, 30), at(20))
    assert is_episode_covered(_alert(10, 30), at(5)), "нарушение старше последнего алерта новых не создаёт"
    assert not is_episode_covered(_alert(10, 30), at(31))


def test_late_policy_decides_closing_on_creation() -> None:
    fr1 = default_alert_types()["FR-1"]
    assert not closes_on_creation(fr1, late=True)
    assert not closes_on_creation(replace(fr1, late_policy=LatePolicy.NOTIFY_WITHOUT_ESCALATION), late=True)
    auto = replace(fr1, late_policy=LatePolicy.AUTO_RESOLVE_WITH_REPORT)
    assert closes_on_creation(auto, late=True)
    assert not closes_on_creation(auto, late=False)


def test_late_and_manual_types_are_not_closed_by_readings() -> None:
    types = default_alert_types()
    assert auto_closes_by_readings(types["FR-1"], late=False)
    assert not auto_closes_by_readings(types["FR-1"], late=True)
    assert not auto_closes_by_readings(types["FR-3"], late=False)
