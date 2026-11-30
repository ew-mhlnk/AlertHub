"""Событие рейса от TmsBridge после проверки по контракту (ТЗ 5.7, 5.10; AGENTS 4, п. 13)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.trip import TripCriteria


class TripEventKind(StrEnum):
    """Routing key события tms.events."""

    OPENED = "trip.opened"
    UPDATED = "trip.updated"
    CLOSED = "trip.closed"
    ORDER_CANCELLED = "order.cancelled"


@dataclass(frozen=True, slots=True)
class PointSnapshot:
    """Точка TPOINTS: центр и радиус геозоны."""

    tms_point_id: str
    lat: float
    lon: float
    radius_m: float


@dataclass(frozen=True, slots=True)
class LegSnapshot:
    """Задание рейса TIREIS как оно пришло. reefer_mode_code — REGIMHOU как есть, перевод по справочнику."""

    tms_leg_id: str
    tms_order_id: str
    sequence: int
    is_reefer: bool
    reefer_mode_code: int | None
    criteria: tuple[TripCriteria, ...]
    loading_point: PointSnapshot | None
    unloading_point: PointSnapshot | None


@dataclass(frozen=True, slots=True)
class TripSnapshot:
    """Полный снимок рейса из V_ALERT_TRIP (5.6). Ответственных (employees) сохраняет модуль Identity (5.9)."""

    planned_start: datetime
    planned_end: datetime | None
    closed_at: datetime | None
    tms_trailer_id: str
    trailer_plate: str | None
    legs: tuple[LegSnapshot, ...]
    employees: tuple[TmsEmployee, ...] = ()
    tms_tractor_id: str | None = None


@dataclass(frozen=True, slots=True)
class OrderCancellation:
    """Отмена заказа TZACAZ (order.cancelled)."""

    tms_order_id: str
    cancelled_at: datetime


@dataclass(frozen=True, slots=True)
class TripEvent:
    """Событие trip.* или order.cancelled. Ровно одно из snapshot / cancellation заполнено.

    snapshot_version — максимальный CHANGED_AT снимка: событие старше сохранённого игнорируется,
    поэтому порядок доставки не важен (AGENTS 4, п. 13).
    """

    message_id: UUID
    kind: TripEventKind
    tms_trip_id: str
    snapshot_version: datetime
    occurred_at: datetime
    snapshot: TripSnapshot | None = None
    cancellation: OrderCancellation | None = None
