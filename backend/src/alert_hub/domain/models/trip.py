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

    @property
    def range_set(self) -> bool:
        """Диапазон заполнен. В TMS пустое поле — это 0, и 0..0 означает «менеджер не выставил» (4.1.1; D-9)."""
        if self.temp_min is None or self.temp_max is None:
            return False
        return (self.temp_min, self.temp_max) != (0, 0)

    @property
    def setpoint_set(self) -> bool:
        """Setpoint заполнен. 0 вне диапазона — пустое поле TMS, а не режим 0 °C (D-9)."""
        if self.setpoint is None or self.temp_min is None or self.temp_max is None:
            return bool(self.setpoint)
        return self.setpoint != 0 or (self.range_set and self.temp_min <= 0 <= self.temp_max)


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


def temperature_set(mode: ReeferMode | None, criteria: tuple[TripCriteria, ...]) -> bool:
    """В заказе выставлены режим и диапазон хотя бы одной камеры (D-9, D-14)."""
    return mode is not None and any(item.range_set for item in criteria)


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
    def temperature_missing(self) -> bool:
        """В заказе в работе нет режима или диапазона (D-9, D-14). Одной уставки мало: FR-1 смотрит на диапазон."""
        if not self.is_reefer or not self.is_active:
            return False
        return not temperature_set(self.reefer_mode, self.criteria)

    @property
    def is_active(self) -> bool:
        """Задание ещё выполняется или ждёт своей очереди: не отменено и не выполнено."""
        return not self.is_cancelled and self.completed_at is None

    @property
    def points_known(self) -> bool:
        """Есть геозоны и загрузки, и выгрузки: только тогда ясно, что дверь открыта в пути, а не на точке (D-13)."""
        return {geofence.kind for geofence in self.geofences} == {GeofenceKind.LOADING, GeofenceKind.UNLOADING}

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
