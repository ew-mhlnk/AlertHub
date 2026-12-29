"""Какие события уходят в Alert Hub при изменениях в TMS (ТЗ 5.7; D-11, D-12)."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from contracts import problems
from tms_bridge.sync_trips import SyncRules, SyncTrips
from tms_data import START, FakePublished, FakePublisher, FakeTms, trip_row


class Bridge:
    """Сверка поверх подделок."""

    def __init__(self) -> None:
        self.tms = FakeTms(trip_row())
        self.publisher = FakePublisher()
        self.published = FakePublished()
        self.sync = SyncTrips(self.tms, self.publisher, self.published, SyncRules(ZoneInfo("Europe/Minsk"), 60))

    async def events(self) -> list[str]:
        """Полная сверка; каждое событие проверяется по контракту."""
        await self.sync.sync_all()
        for event in self.publisher.events:
            assert problems("tms-events.schema.json", event.body) == []
        return self.publisher.take()


@pytest.fixture
async def bridge() -> Bridge:
    """Мост, который уже отправил рейс 100."""
    result = Bridge()
    assert await result.events() == ["trip.opened"]
    return result


async def test_unchanged_trip_is_not_sent_again(bridge: Bridge) -> None:
    assert await bridge.events() == []


async def test_changed_range_is_sent(bridge: Bridge) -> None:
    bridge.tms.rows = [trip_row(TEMP_MAX_1=8)]
    assert await bridge.events() == ["trip.updated"]


async def test_order_cancellation_goes_before_snapshot(bridge: Bridge) -> None:
    bridge.tms.rows = [trip_row(IS_CANCELLED=1, CANCELLED_AT=START)]
    assert await bridge.events() == ["order.cancelled", "trip.updated"]
    assert await bridge.events() == []
    bridge.tms.rows = [trip_row()]
    assert await bridge.events() == ["trip.updated"]  # отмену отменили


async def test_two_cancelled_orders_have_different_message_ids(bridge: Bridge) -> None:
    cancelled = {"IS_CANCELLED": 1, "CANCELLED_AT": None}
    bridge.tms.rows = [trip_row(**cancelled), trip_row(LEG_ID=901, ORDER_ID=501, **cancelled)]
    await bridge.sync.sync_all()
    assert len({event.body["message_id"] for event in bridge.publisher.events}) == 3


async def test_closed_then_reopened_trip(bridge: Bridge) -> None:
    bridge.tms.rows = [trip_row(DATE_END=START)]
    assert await bridge.events() == ["trip.closed"]
    assert await bridge.events() == []
    bridge.tms.rows = [trip_row()]
    assert await bridge.events() == ["trip.opened"]


@pytest.mark.parametrize("rows", [[], [trip_row(WAYBILL_STATUS=1)]])
async def test_deleted_trip_or_undone_start_is_cancelled(bridge: Bridge, rows: list[dict[str, object]]) -> None:
    bridge.tms.rows = list(rows)
    assert await bridge.events() == ["trip.cancelled"]
    assert await bridge.events() == []


async def test_version_grows_even_if_oracle_clock_stands(bridge: Bridge) -> None:
    first = bridge.published.trips["100"].version
    bridge.tms.rows = [trip_row(TEMP_MAX_1=8)]
    await bridge.events()
    assert bridge.published.trips["100"].version > first


async def test_old_closed_trips_are_not_sent() -> None:
    bridge = Bridge()
    bridge.tms.rows = [trip_row(DATE_END=START)]
    await bridge.sync.sync_changed(["100"])
    assert bridge.publisher.take() == []


async def test_edit_of_forgotten_open_trip_does_not_start_control() -> None:
    bridge = Bridge()
    bridge.tms.rows = [trip_row(DATE_START=START - timedelta(days=6000))]
    await bridge.sync.sync_changed(["100"])
    assert bridge.publisher.take() == []


async def test_failed_publication_is_repeated(bridge: Bridge) -> None:
    bridge.tms.rows = [trip_row(TEMP_MAX_1=8)]
    bridge.publisher.is_down = True
    with pytest.raises(ConnectionError):
        await bridge.sync.sync_all()
    bridge.publisher.is_down = False
    assert await bridge.events() == ["trip.updated"]


async def test_trip_being_edited_is_skipped_by_full_sync(bridge: Bridge) -> None:
    bridge.tms.rows = [trip_row(TEMP_MAX_1=8)]
    await bridge.sync.sync_all(skip=["100"])
    assert bridge.publisher.take() == []


async def test_mass_disappearance_does_not_cancel_control() -> None:
    bridge = Bridge()
    bridge.tms.rows = [trip_row(TRIP_ID=number) for number in range(1, 21)]
    await bridge.events()
    bridge.tms.rows = [trip_row(TRIP_ID=1, TEMP_MAX_1=8)]
    assert await bridge.events() == ["trip.updated"]
    assert len(await bridge.published.open_trip_ids()) == 20
