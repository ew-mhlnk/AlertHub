"""PostgreSQL: заказы TMS вне открытых рейсов (D-18)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.tms import TmsOrder
from alert_hub.domain.models.order_event import OrderState

_SAVE = text(
    "INSERT INTO tms_orders (tms_order_id, state, manager_id, snapshot_version) "
    "VALUES (:tms_order_id, :state, :manager_id, :snapshot_version) ON CONFLICT (tms_order_id) DO UPDATE SET "
    "state = EXCLUDED.state, manager_id = COALESCE(EXCLUDED.manager_id, tms_orders.manager_id), "
    "snapshot_version = EXCLUDED.snapshot_version WHERE tms_orders.snapshot_version < EXCLUDED.snapshot_version "
    "RETURNING tms_order_id"
)
_FIND = text("SELECT tms_order_id, state, manager_id, snapshot_version FROM tms_orders WHERE tms_order_id = :order_id")
_IN_OPEN_TRIP = text(
    "SELECT EXISTS (SELECT 1 FROM trip_legs l JOIN trips t ON t.id = l.trip_id "
    "WHERE l.tms_order_id = :tms_order_id AND l.status <> 'cancelled' AND t.status = 'open')"
)


class SqlTmsOrders:
    """Реализация TmsOrderRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find(self, tms_order_id: str) -> TmsOrder | None:
        """Сохранённое состояние заказа."""
        row = (await self._connection.execute(_FIND, {"order_id": tms_order_id})).first()
        if row is None:
            return None
        return TmsOrder(row.tms_order_id, OrderState(row.state), row.manager_id, row.snapshot_version)

    async def save(self, order: TmsOrder) -> bool:
        """Вставка или замена более старого состояния одним запросом: параллельная запись не потеряется."""
        parameters = {
            "tms_order_id": order.tms_order_id,
            "state": order.state.value,
            "manager_id": order.manager_id,
            "snapshot_version": order.snapshot_version,
        }
        return (await self._connection.execute(_SAVE, parameters)).first() is not None

    async def is_in_open_trip(self, tms_order_id: str) -> bool:
        """Есть ли заказ в открытом рейсе."""
        return bool((await self._connection.execute(_IN_OPEN_TRIP, {"tms_order_id": tms_order_id})).scalar_one())
