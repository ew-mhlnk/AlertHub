"""Построители тестовых данных этапа 2: показания, рейс с заданием, типы алертов как в миграции 0009."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.statuses import ClosingPolicy, LatePolicy
from alert_hub.domain.binding.geo import circle_polygon
from alert_hub.domain.binding.trip_binding import TripBinding
from alert_hub.domain.models.enums import GeofenceKind, ReeferMode, Severity
from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.trip import Geofence, GeoPoint, Trip, TripCriteria, TripLeg, TripUnitPeriod
from alert_hub.domain.rules.rule import RuleContext, RuleSettings

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
"""То же «сейчас», что у helpers.ingestion_fakes.NOW."""
UNIT = "U1"
TRIP_START = NOW - timedelta(hours=4)
LOADING = GeoPoint(53.9006, 27.5590)
UNLOADING = GeoPoint(52.4345, 30.9754)
ON_THE_ROAD = GeoPoint(53.2, 29.2)

TRIP_KEY = "{type_code}:trip:{trip_id} || {type_code}:unit:{unit_id}"
COMPARTMENT_KEY = "{type_code}:trip:{trip_id}:c{compartment}"


def at(minutes: float) -> datetime:
    """Время через minutes минут после NOW − 2 ч (все показания тестов внутри рейса)."""
    return NOW - timedelta(hours=2) + timedelta(minutes=minutes)


def reading(signal: Signal, minutes: float, **values: object) -> Reading:
    """Показание трекера UNIT в момент at(minutes). Каждое — своё сообщение, если message_id не задан."""
    message_id = values.pop("message_id", None)
    sensor = values.pop("sensor", signal.value)
    position = values.pop("point", ON_THE_ROAD)
    assert isinstance(position, GeoPoint | None)
    return Reading(
        message_id=message_id if isinstance(message_id, UUID) else uuid4(),
        unit_id=UNIT,
        signal=signal,
        sensor=str(sensor),
        recorded_at=at(minutes),
        received_at=at(minutes) + timedelta(seconds=2),
        lat=position.lat if position else None,
        lon=position.lon if position else None,
        **values,  # type: ignore[arg-type]
    )


def temperatures(compartment: int, values_by_minute: dict[float, float]) -> list[Reading]:
    """Ряд температур одной камеры."""
    return [
        reading(Signal.TEMPERATURE, minute, compartment=compartment, numeric_value=value, sensor=f"t{compartment}")
        for minute, value in values_by_minute.items()
    ]


def geofence(kind: GeofenceKind, center: GeoPoint, radius_m: float = 300) -> Geofence:
    """Геозона-круг."""
    return Geofence(kind, center, radius_m, circle_polygon(center, radius_m, 8), tms_point_id=kind.value)


def leg(**changes: object) -> TripLeg:
    """Рефзадание на две камеры: +2…+6 °C (setpoint 4) и −20…−16 °C (setpoint −18), режим continuous."""
    base = TripLeg(
        id=uuid4(),
        tms_leg_id="880001",
        tms_order_id="660001",
        sequence=1,
        status="pending",
        is_reefer=True,
        reefer_mode=ReeferMode.CONTINUOUS,
        criteria=(TripCriteria(1, 2, 6, 4, None), TripCriteria(2, -20, -16, -18, None)),
        geofences=(geofence(GeofenceKind.LOADING, LOADING), geofence(GeofenceKind.UNLOADING, UNLOADING)),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def trip(*legs: TripLeg, unit_id: str = UNIT, tms_trip_id: str = "T-100") -> Trip:
    """Открытый рейс с одним периодом трекера с TRIP_START."""
    return Trip(
        id=uuid4(),
        tms_trip_id=tms_trip_id,
        status="open",
        planned_start=TRIP_START,
        planned_end=None,
        closed_at=None,
        snapshot_version=TRIP_START,
        legs=legs or (leg(),),
        responsibles=(),
        unit_periods=(TripUnitPeriod(unit_id, TRIP_START, None),),
    )


def binding(trip_leg: TripLeg | None = None) -> TripBinding:
    """Привязка показаний к рейсу с заданием trip_leg (по умолчанию — leg())."""
    chosen = trip_leg if trip_leg is not None else leg()
    return TripBinding(trip=trip(chosen), leg=chosen, window_from=TRIP_START, window_to=None)


def context(readings: list[Reading], settings: RuleSettings, trip_binding: TripBinding | None = None) -> RuleContext:
    """Контекст правила по показаниям (в любом порядке — движок сам упорядочит по recorded_at)."""
    return RuleContext(UNIT, readings, settings, trip_binding)


def settings(delay_min: float = 0, window_min: float = 0, **extra: float) -> RuleSettings:
    """Настройки правила в минутах."""
    return RuleSettings(
        trigger_delay_sec=int(delay_min * 60),
        auto_resolve_window_sec=int(window_min * 60),
        hysteresis=float(extra.get("hysteresis", 0)),
        setpoint_tolerance=int(extra.get("setpoint_tolerance", 0)),
    )


def alert_type(code: str, rule_settings: RuleSettings, **changes: object) -> AlertType:
    """Тип алерта; по умолчанию авто-закрываемый, escalate_normally, ключ по рейсу."""
    base = AlertType(
        code=code,
        default_severity=Severity.MEDIUM,
        closing_policy=ClosingPolicy.ALL_REQUIRED,
        auto_resolvable=True,
        late_policy=LatePolicy.ESCALATE_NORMALLY,
        dedup_template=TRIP_KEY,
        evidence_before_sec=300,
        rule_settings=rule_settings,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def _alarm_type(code: str) -> AlertType:
    """FR-3 и FR-4: критичные, без авто-закрытия, все уровни сразу (FR-42)."""
    return alert_type(code, settings(), auto_resolvable=False, default_severity=Severity.CRITICAL,
                      notify_all_levels=True)  # fmt: skip


def _tech_type(code: str, dedup_template: str) -> AlertType:
    """Технический тип, который закрывает любой получатель и который не склеивается в сводку."""
    return alert_type(code, settings(), closing_policy=ClosingPolicy.ANY, digest_allowed=False,
                      dedup_template=dedup_template)  # fmt: skip


def default_alert_types() -> dict[str, AlertType]:
    """Типы с теми же значениями, что заводят миграции 0009, 0010, 0012, 0013, 0017 и 0028."""
    types = [
        alert_type("FR-1", settings(10, 10, hysteresis=1), dedup_template=COMPARTMENT_KEY),
        alert_type("FR-1a", settings(30, 0, setpoint_tolerance=1), dedup_template=COMPARTMENT_KEY),
        alert_type("FR-1b", settings(5, 0), dedup_template="{type_code}:trip:{trip_id}:c-"),
        alert_type("FR-1c", settings(5, 0), dedup_template=COMPARTMENT_KEY),
        alert_type("FR-2", settings()),
        _alarm_type("FR-3"),
        _alarm_type("FR-4"),
        alert_type("TECH-DLQ", settings(), auto_resolvable=False, dedup_template="TECH-DLQ:{source}:{routing_key}"),
        alert_type("TECH-GAP", settings(), auto_resolvable=False, dedup_template="TECH-GAP:unit:{unit_id}"),
        alert_type("TECH-TRIP-UNIT", settings(), dedup_template="TECH-TRIP-UNIT:trip:{trip_id}"),
        _tech_type("TECH-TRIP-TEMP", "TECH-TRIP-TEMP:order:{order_id}"),
        _tech_type("TECH-TRIP-DATES", "TECH-TRIP-DATES:order:{order_id}"),
        _tech_type("TECH-TRIP-POINT", "TECH-TRIP-POINT:point:{point}"),
        _tech_type(
            "TECH-DELIVERY", "TECH-DELIVERY:employee:{employee_id} || TECH-DELIVERY:recipients:{origin_type_code}"
        ),
        _tech_type("TECH-EMPLOYEE", "TECH-EMPLOYEE:tms:{tms_employee_id}"),
    ]
    return {item.code: item for item in types}
