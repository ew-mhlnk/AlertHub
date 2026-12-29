"""Сотрудники и заказы вне рейсов: отправляются только изменения (D-15, D-18)."""

from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from contracts import problems
from tms_bridge.ports import RowsRead
from tms_bridge.sync_records import SyncEmployees, SyncOrders
from tms_bridge.sync_trips import SyncRules
from tms_data import NOW, START, FakePublisher, FakeRecords, FakeTms, employee_row, order_row


class Bridge:
    """Сверка сотрудников и заказов поверх подделок."""

    def __init__(self) -> None:
        self.tms = FakeTms()
        self.publisher = FakePublisher()
        rules = SyncRules(ZoneInfo("Europe/Minsk"), 60)
        self.staff = SyncEmployees(self.tms, self.publisher, FakeRecords())
        self.orders = SyncOrders(self.tms, self.publisher, FakeRecords(), rules)

    async def sent(self, sync: SyncEmployees | SyncOrders) -> dict[str, Any]:
        """Сверка: номер → снимок; каждое событие проверяется по контракту."""
        await sync.sync_all()
        bodies = [event.body for event in self.publisher.events]
        for body in bodies:
            assert problems("tms-events.schema.json", body) == []
        self.publisher.take()
        return {body.get("tms_order_id") or body["tms_employee_id"]: body["snapshot"] for body in bodies}


@pytest.fixture
def bridge() -> Bridge:
    return Bridge()


async def test_every_employee_is_sent_once_with_position(bridge: Bridge) -> None:
    sent = await bridge.sent(bridge.staff)
    assert set(sent) == {"10", "20"}
    assert (sent["10"]["tabn"], sent["10"]["position_code"]) == ("1010", "0")  # 0 — тоже должность
    assert sent["10"]["position_title"] == "бухгалтер"
    assert await bridge.sent(bridge.staff) == {}


async def test_changed_dismissed_and_returned_employee(bridge: Bridge) -> None:
    await bridge.sent(bridge.staff)
    bridge.tms.staff = [employee_row(10, PHONE=375291111111)]
    sent = await bridge.sent(bridge.staff)
    assert sent["10"]["phone"] == "375291111111"
    assert sent["20"] == {"active": False}
    assert await bridge.sent(bridge.staff) == {}
    bridge.tms.staff.append(employee_row(20))
    assert (await bridge.sent(bridge.staff))["20"]["active"] is True


async def test_empty_view_does_not_dismiss_everybody(bridge: Bridge) -> None:
    bridge.tms.staff = [employee_row(number) for number in range(1, 21)]
    await bridge.sent(bridge.staff)
    bridge.tms.staff = []
    assert await bridge.sent(bridge.staff) == {}


async def test_waiting_order_is_sent_with_manager_and_empty_fields(bridge: Bridge) -> None:
    bridge.tms.orders = [order_row(PLANNED_UNLOADING=None), order_row(502, MANAGER_ID=None)]
    sent = await bridge.sent(bridge.orders)
    assert sent["501"]["order"]["planned_unloading_at"] is None
    assert (sent["501"]["manager"]["role"], sent["501"]["manager"]["tabn"]) == ("manager", "1020")
    assert sent["502"]["manager"] is None
    assert await bridge.sent(bridge.orders) == {}


@pytest.mark.parametrize(
    ("changes", "state"),
    [
        ({"STARTED": 1}, "in_trip"),
        ({"IS_CANCELLED": 1}, "gone"),
        ({"IS_CANCELLED": 1, "STARTED": 1}, "gone"),
        ({"ORDER_CREATED": START - timedelta(days=61)}, "gone"),
    ],
)
async def test_order_that_stopped_waiting_is_reported_once(bridge: Bridge, changes: dict[str, Any], state: str) -> None:
    bridge.tms.orders = [order_row()]
    await bridge.sent(bridge.orders)
    bridge.tms.orders = [order_row(**changes)]
    assert await bridge.sent(bridge.orders) == {"501": {"state": state}}
    assert await bridge.sent(bridge.orders) == {}


async def test_incomplete_waiting_list_does_not_close_requests(bridge: Bridge, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge.tms.orders = [order_row(number) for number in range(1, 21)]
    await bridge.sent(bridge.orders)

    async def nothing(_max_age_days: int) -> RowsRead:
        return RowsRead([], NOW)

    with monkeypatch.context() as broken:
        broken.setattr(bridge.tms, "waiting_orders", nothing)
        assert await bridge.sent(bridge.orders) == {}
    assert await bridge.sent(bridge.orders) == {}  # список снова полон: менеджеров второй раз не просим


async def test_deleted_order_is_gone_and_returned_order_waits_again(bridge: Bridge) -> None:
    bridge.tms.orders = [order_row()]
    await bridge.sent(bridge.orders)
    bridge.tms.orders = []
    assert await bridge.sent(bridge.orders) == {"501": {"state": "gone"}}
    bridge.tms.orders = [order_row()]
    assert (await bridge.sent(bridge.orders))["501"]["state"] == "waiting"


async def test_failed_publication_is_repeated(bridge: Bridge) -> None:
    bridge.tms.orders = [order_row()]
    bridge.publisher.is_down = True
    with pytest.raises(ConnectionError):
        await bridge.orders.sync_all()
    bridge.publisher.is_down = False
    assert set(await bridge.sent(bridge.orders)) == {"501"}
