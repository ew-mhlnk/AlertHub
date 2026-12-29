"""Событие order.updated: заказ TMS вне открытого рейса (D-18)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.trip_event import LegSnapshot


class OrderState(StrEnum):
    """Где заказ сейчас. in_trip — рейс открыт, дальше заказ проверяется по снимку рейса."""

    WAITING = "waiting"
    IN_TRIP = "in_trip"
    GONE = "gone"


@dataclass(frozen=True, slots=True)
class OrderEvent:
    """order — поля заказа в том же виде, что задание рейса (номер задания равен номеру заказа).

    Есть только у ждущего заказа. manager — кто вёл заказ последним; None — в TMS это не сотрудник.
    """

    message_id: UUID
    tms_order_id: str
    snapshot_version: datetime
    occurred_at: datetime
    state: OrderState
    order: LegSnapshot | None = None
    manager: TmsEmployee | None = None
