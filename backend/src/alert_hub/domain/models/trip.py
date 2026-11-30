"""Рейс TMS: задания, критерии, геозоны, ответственные и периоды прицепов (ТЗ 5.6, 5.7, 6.1; AGENTS 4, пп. 4, 8)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.domain.models.enums import GeofenceKind, RecipientRole, ReeferMode


@dataclass(frozen=True, slots=True)
class TripCriteria:
    """Критерии одной камеры задания: диапазон и setpoint в целых градусах (4.1.1)."""

    compartment: int
    temp_min: int | None
    temp_max: int | None
    setpoint: int | None
    setpoint_tolerance: int | None


@dataclass(frozen=True, slots=True)
class GeoPoint:
    """Точка на карте в градусах WGS 84."""

    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class Geofence:
    """Геозона задания. В TMS — точка с радиусом; полигон строит адаптер TMS (AGENTS 1)."""

    kind: GeofenceKind
    center: GeoPoint
    radius_m: float
    polygon: tuple[GeoPoint, ...]
    tms_point_id: str | None = None


@dataclass(frozen=True, slots=True)
class TripLeg:
    """Задание рейса (TIREIS). Критерии и геозоны привязаны к заданию, а не к рейсу (AGENTS 4, п. 8)."""

    id: UUID
    tms_leg_id: str
    tms_order_id: str
    sequence: int
    status: str
    is_reefer: bool
    reefer_mode: ReeferMode | None
    criteria: tuple[TripCriteria, ...]
    geofences: tuple[Geofence, ...]


@dataclass(frozen=True, slots=True)
class TripResponsible:
    """Ответственный по рейсу из TMS (водитель, менеджер)."""

    employee_id: UUID
    role: RecipientRole


@dataclass(frozen=True, slots=True)
class TripUnitPeriod:
    """Какой трекер стоял на рейсе в какой период — для перецепок (5.7; AGENTS 4, п. 4)."""

    unit_id: str
    valid_from: datetime
    valid_to: datetime | None


@dataclass(frozen=True, slots=True)
class Trip:
    """Рейс TMS (TGREIS). tms_trip_id = KREIS, уникален; id — внутренний ключ для связей в БД."""

    id: UUID
    tms_trip_id: str
    status: str
    planned_start: datetime
    planned_end: datetime | None
    closed_at: datetime | None
    snapshot_version: datetime
    legs: tuple[TripLeg, ...]
    responsibles: tuple[TripResponsible, ...]
    unit_periods: tuple[TripUnitPeriod, ...]
