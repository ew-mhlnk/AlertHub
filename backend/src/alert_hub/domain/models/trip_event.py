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
    CANCELLED = "trip.cancelled"
    ORDER_CANCELLED = "order.cancelled"


@dataclass(frozen=True, slots=True)
class PointSnapshot:
    """Точка TPOINTS: центр и радиус геозоны. None — в TMS поле не заполнено (D-13)."""

    tms_point_id: str
    lat: float | None
    lon: float | None
    radius_m: float | None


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
    unloaded_at: datetime | None = None
    """Отметка водителя «убыл» с выгрузки: заказ выполнен (D-10)."""
    cancelled: bool | None = None
    """Отменён ли заказ в TMS. None — источник этого не сообщает, решает только событие order.cancelled."""
    dates_missing: bool = False
    """Менеджер не заполнил дату загрузки или выгрузки (гигиена заказа, D-14)."""
    order_created_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TripSnapshot:
    """Полный снимок рейса из V_ALERT_TRIP (5.6). Ответственных (employees) сохраняет модуль Identity (5.9)."""

    planned_start: datetime
    planned_end: datetime | None
    closed_at: datetime | None
    tms_trailer_id: str | None
    """None — рейс без прицепа, это норма (D-13)."""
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
    """Событие trip.* или order.cancelled. Заполнено ровно одно из snapshot / cancellation / cancelled_at.

    snapshot_version — время чтения снимка в Oracle (D-12): событие старше сохранённого игнорируется,
    поэтому порядок доставки не важен (AGENTS 4, п. 13).
    """

    message_id: UUID
    kind: TripEventKind
    tms_trip_id: str
    snapshot_version: datetime
    occurred_at: datetime
    snapshot: TripSnapshot | None = None
    cancellation: OrderCancellation | None = None
    cancelled_at: datetime | None = None
    """Когда рейс отменили или удалили (trip.cancelled)."""
