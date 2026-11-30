"""Рейс TMS: задания, критерии, геозоны, ответственные и периоды прицепов (ТЗ 5.6, 5.7, 6.1; AGENTS 4, пп. 4, 8)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.domain.models.enums import GeofenceKind, RecipientRole, ReeferMode

TRIP_OPEN = "open"
TRIP_CLOSED = "closed"
TRIP_CANCELLED = "cancelled"
LEG_PENDING = "pending"
LEG_CANCELLED = "cancelled"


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
    unloading_entered_at: datetime | None = None
    completed_at: datetime | None = None

    @property
    def is_cancelled(self) -> bool:
        """Задание отменено вместе с заказом (order.cancelled): по нему ничего не контролируется."""
        return self.status == LEG_CANCELLED

    def criteria_for(self, compartment: int) -> TripCriteria | None:
        """Критерии камеры или None: камеры, которых нет в заказе, не контролируются (4.1.1)."""
        for item in self.criteria:
            if item.compartment == compartment:
                return item
        return None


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
    tms_trailer_id: str | None = None
    """Прицеп из снимка TMS (TPRICEP.KPRIC): по нему трекер ищется заново, если сразу не нашёлся."""
    trailer_plate: str | None = None
    tms_tractor_id: str | None = None
    """Тягач из путевого листа (TPUTLIST.KAVTO): его документы проверяются раз в сутки (ТЗ 5.8; FR-5, FR-6)."""
    tms_driver_id: str | None = None
    """Водитель в TMS (TSOTR.ID): документы водителя проверяются и без табельного номера (ТЗ 5.8)."""
