"""order.updated: заказ вне открытого рейса проверяется сразу после создания (D-18)."""

import structlog

from alert_hub.application.ports.tms import TmsOrder, TripEventStore
from alert_hub.application.use_cases.identify_tms_employee import IdentifyTmsEmployee
from alert_hub.application.use_cases.order_hygiene_alerts import OrderHygieneAlerts
from alert_hub.domain.models.order_event import OrderEvent, OrderState

logger = structlog.get_logger(__name__)


class ApplyOrder:
    """Запоминает заказ и его менеджера, просит заполнить поля или снимает просьбы."""

    def __init__(self, identify: IdentifyTmsEmployee, hygiene: OrderHygieneAlerts) -> None:
        self._identify = identify
        self._hygiene = hygiene

    async def execute(self, store: TripEventStore, event: OrderEvent) -> None:
        """Событие старше сохранённого пропускается: порядок доставки не важен (AGENTS 4, п. 13)."""
        known = await store.tms_orders.find(event.tms_order_id)
        if known is not None and known.snapshot_version >= event.snapshot_version:
            # До карточки менеджера: старое событие не должно вернуть ему прежний телефон.
            logger.info("order_event_outdated", tms_order_id=event.tms_order_id)
            return
        manager_id = None if event.manager is None else await self._identify.execute(store, event.manager)
        order = TmsOrder(event.tms_order_id, event.state, manager_id, event.snapshot_version)
        if not await store.tms_orders.save(order):
            logger.info("order_event_outdated", tms_order_id=event.tms_order_id)
            return
        if event.state is OrderState.GONE:
            await self._hygiene.settle_order(store, event.tms_order_id)
        elif event.order is not None and not await store.tms_orders.is_in_open_trip(event.tms_order_id):
            # Рейс мог открыться раньше, чем дошло это событие: тогда прав его снимок.
            await self._hygiene.check_waiting(store, event.order)
        logger.info("order_saved", tms_order_id=event.tms_order_id, state=event.state.value)
