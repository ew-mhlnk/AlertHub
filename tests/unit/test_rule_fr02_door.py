"""FR-2: дверь открыта вне геозон погрузки и выгрузки; закрытие двери закрывает нарушение (NFR-10)."""

from alert_hub.domain.binding.geo import distance_m
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.trip import GeoPoint
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.fr02_door import DoorRule
from alert_hub.domain.rules.rule import RuleDecision
from helpers.rules_builders import (
    LOADING,
    ON_THE_ROAD,
    UNLOADING,
    at,
    binding,
    context,
    geofence,
    leg,
    reading,
    settings,
)

RULE = DoorRule()


def _door(minute: float, state: str, point: GeoPoint | None = ON_THE_ROAD) -> Reading:
    return reading(Signal.DOOR, minute, state_value=state, point=point, sensor="door1")


def _decide(readings: list[Reading]) -> RuleDecision:
    [decision] = evaluate(RULE, context(readings, settings(), binding()))
    return decision


def test_open_on_the_road_fires_immediately() -> None:
    decision = _decide([_door(0, "open")])
    assert decision.episode is not None
    assert decision.episode.confirmed_at == at(0)


def test_open_at_loading_or_unloading_is_normal() -> None:
    assert _decide([_door(0, "open", LOADING), _door(5, "open", UNLOADING)]).episode is None


def test_geofence_boundary_is_inside() -> None:
    # Точка ~299 м к северу от центра выгрузки: внутри радиуса 300 м.
    edge = GeoPoint(UNLOADING.lat + 0.00269, UNLOADING.lon)
    assert 290 < distance_m(UNLOADING, edge) < 300
    assert _decide([_door(0, "open", edge)]).episode is None
    outside = GeoPoint(UNLOADING.lat + 0.0028, UNLOADING.lon)
    assert _decide([_door(0, "open", outside)]).episode is not None


def test_open_without_coordinates_is_violation() -> None:
    assert _decide([_door(0, "open", None)]).episode is not None


def test_closing_the_door_clears() -> None:
    assert _decide([_door(0, "open"), _door(3, "closed")]).cleared_at == at(3)


def test_late_close_gives_cleared_episode() -> None:
    decision = _decide([_door(3, "closed"), _door(0, "open")])
    assert decision.episode is not None
    assert decision.episode.cleared_at == at(3)


def test_without_trip_door_is_not_checked() -> None:
    assert evaluate(RULE, context([_door(0, "open")], settings(), None)) == ()


def test_open_door_is_skipped_when_order_point_has_no_coordinates() -> None:
    # У выгрузки нет координат (D-13): открытие может быть на ней, поэтому алерта нет, а закрытие — норма.
    only_loading = leg(geofences=(geofence(GeofenceKind.LOADING, LOADING),))
    opened = context([_door(0, "open")], settings(), binding(only_loading))
    assert [item for item in evaluate(RULE, opened) if item.episode is not None] == []
    at_loading = context([_door(0, "open", LOADING), _door(1, "closed")], settings(), binding(only_loading))
    assert len(RULE.observe(at_loading)) == 2
