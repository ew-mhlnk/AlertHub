"""FR-1c: камера заказа выключена или её нет на установке (ТЗ 4.1.1; NFR-10)."""

from uuid import uuid4

from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr01c_camera_power import CameraPowerRule
from alert_hub.domain.rules.rule import RuleDecision
from helpers.rules_builders import at, binding, context, reading, settings

RULE = CameraPowerRule()
SETTINGS = settings(5, 0)


def _snapshot(minute: float, unit_power: str, compartments: dict[int, str]) -> list[Reading]:
    message_id = uuid4()
    readings = [reading(Signal.UNIT_POWER, minute, state_value=unit_power, message_id=message_id)]
    for compartment, power in compartments.items():
        readings.append(
            reading(Signal.COMPARTMENT_POWER, minute, compartment=compartment, state_value=power, message_id=message_id)
        )
    return readings


def _by_compartment(readings: list[Reading]) -> dict[int | None, RuleDecision]:
    return {
        decision.subject.compartment: decision for decision in evaluate(RULE, context(readings, SETTINGS, binding()))
    }


def test_compartment_off_longer_than_delay_fires() -> None:
    decisions = _by_compartment(_snapshot(0, "on", {1: "on", 2: "off"}) + _snapshot(5, "on", {1: "on", 2: "off"}))
    assert decisions[2].episode is not None
    assert decisions[1].episode is None


def test_all_on_does_not_fire() -> None:
    decisions = _by_compartment(_snapshot(0, "on", {1: "on", 2: "on"}) + _snapshot(30, "on", {1: "on", 2: "on"}))
    assert all(decision.episode is None for decision in decisions.values())


def test_unit_power_off_means_every_required_compartment_is_off() -> None:
    decisions = _by_compartment(_snapshot(0, "off", {1: "on", 2: "on"}) + _snapshot(5, "off", {1: "on", 2: "on"}))
    assert decisions[1].episode is not None
    assert decisions[2].episode is not None


def test_order_compartment_missing_on_unit_is_violation() -> None:
    # Заказ требует две камеры, а установка однокамерная (4.1.1).
    decisions = _by_compartment(_snapshot(0, "on", {1: "on"}) + _snapshot(5, "on", {1: "on"}))
    assert decisions[2].episode is not None


def test_shorter_than_delay_and_power_on_change_clears() -> None:
    readings = _snapshot(0, "on", {1: "on", 2: "off"}) + _snapshot(4, "on", {1: "on", 2: "on"})
    assert _by_compartment(readings)[2].episode is None
    turned_on = _snapshot(0, "on", {1: "on", 2: "off"}) + _snapshot(5, "on", {1: "on", 2: "off"})
    turned_on.append(reading(Signal.COMPARTMENT_POWER, 6, compartment=2, state_value="on"))
    assert _by_compartment(turned_on)[2].cleared_at == at(6)


def test_single_change_event_says_nothing_about_other_compartments() -> None:
    change = [reading(Signal.COMPARTMENT_POWER, 0, compartment=1, state_value="on")]
    assert set(_by_compartment(change)) == {1}


def test_late_power_on_gives_cleared_episode() -> None:
    readings = [reading(Signal.COMPARTMENT_POWER, 9, compartment=2, state_value="on")]
    readings += _snapshot(0, "on", {1: "on", 2: "off"}) + _snapshot(6, "on", {1: "on", 2: "off"})
    decision = _by_compartment(readings)[2]
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(9)
