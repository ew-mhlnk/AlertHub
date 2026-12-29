"""Строки V_ALERT_TRIP и подделки портов для тестов без Oracle, RabbitMQ и PostgreSQL."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from tms_bridge.events import BridgeEvent, PublishedTrip
from tms_bridge.ports import AuditRecord, RowsRead, TripsRead
from tms_bridge.records import PublishedRecord
from tms_bridge.tms_rows import Row, TripState, group_trips

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
START = datetime(2026, 12, 29, 8, 0)  # noqa: DTZ001 — в TMS местное время без пояса


def employee_row(number: int, **changes: Any) -> dict[str, Any]:
    """Работающий сотрудник из V_ALERT_EMPLOYEE."""
    row: dict[str, Any] = {
        "EMPLOYEE_ID": number, "TABN": number + 1000, "FULL_NAME": "Тест", "EMAIL": None, "PHONE": 375290000000,
        "POSITION_CODE": 0,
        "POSITION_TITLE": "бухгалтер",
    }  # fmt: skip
    return {**row, **changes}


EMPLOYEES: dict[int, Row] = {number: employee_row(number) for number in (10, 20)}


def trip_row(**changes: Any) -> dict[str, Any]:
    """Открытый рейс 100 с одним полностью заполненным заказом 500."""
    row: dict[str, Any] = {
        "READ_AT": NOW, "TRIP_ID": 100, "TRIP_STATUS": 0, "DATE_START": START, "DATE_END": None, "WAYBILL_ID": 7,
        "WAYBILL_STATUS": 2, "TRACTOR_ID": 3, "TRAILER_ID": 4, "TRAILER_PLATE": "A1234B-7", "DRIVER1_ID": 10,
        "DRIVER2_ID": None, "LEG_ID": 900, "ORDER_ID": 500, "REEFER_MODE": 3, "SETPOINT_1": 4, "TEMP_MIN_1": 2,
        "TEMP_MAX_1": 6, "SETPOINT_2": 0, "TEMP_MIN_2": 0, "TEMP_MAX_2": 0, "LOADING_POINT_ID": 1,
        "LOADING_LAT": 53.9, "LOADING_LON": 27.5, "LOADING_RADIUS": 300, "UNLOADING_POINT_ID": 2,
        "UNLOADING_LAT": 52.4, "UNLOADING_LON": 30.9, "UNLOADING_RADIUS": 300, "PLANNED_LOADING": START,
        "PLANNED_UNLOADING": START + timedelta(days=1), "ORDER_CREATED": START - timedelta(days=2), "IS_CANCELLED": 0,
        "CANCELLED_AT": None, "UNLOADED": None, "MANAGER_ID": 20,
    }  # fmt: skip
    return {**row, **changes}


def order_row(number: int = 501, **changes: Any) -> dict[str, Any]:
    """Заказ из V_ALERT_ORDER, который ждёт рейса."""
    names = ("REEFER_MODE", "PLANNED_LOADING", "PLANNED_UNLOADING", "ORDER_CREATED", "IS_CANCELLED", "MANAGER_ID")
    prefixes = ("SETPOINT_", "TEMP_", "LOADING_", "UNLOADING_")
    fields = {key: value for key, value in trip_row().items() if key in names or key.startswith(prefixes)}
    return {**fields, "ORDER_ID": number, "STARTED": 0, **changes}


class FakeTms:
    """TmsSource над списком строк."""

    def __init__(self, *rows: Row) -> None:
        self.rows: list[Row] = list(rows)
        self.staff: list[Row] = list(EMPLOYEES.values())
        self.orders: list[Row] = []

    async def recent_changes(self, window_sec: float) -> Sequence[AuditRecord]:
        return []

    async def open_trips(self, max_age_days: int) -> TripsRead:
        opened = [row for row in self.rows if row["WAYBILL_STATUS"] == 2 and row["DATE_END"] is None]
        return TripsRead(tuple(group_trips(opened)), NOW)

    async def trips_by_ids(self, trip_ids: Iterable[str]) -> TripsRead:
        wanted = set(trip_ids)
        return TripsRead(tuple(group_trips([row for row in self.rows if str(row["TRIP_ID"]) in wanted])), NOW)

    async def employees(self, employee_ids: Iterable[int]) -> Mapping[int, Row]:
        return {number: EMPLOYEES[number] for number in employee_ids if number in EMPLOYEES}

    async def all_employees(self) -> RowsRead:
        return RowsRead(self.staff, NOW)

    async def waiting_orders(self, max_age_days: int) -> RowsRead:
        oldest = START - timedelta(days=max_age_days)
        waiting = [row for row in self.orders if not row["STARTED"] and not row["IS_CANCELLED"]]
        return RowsRead([row for row in waiting if row["ORDER_CREATED"] >= oldest], NOW)

    async def orders_by_ids(self, order_ids: Iterable[str]) -> RowsRead:
        wanted = set(order_ids)
        return RowsRead([row for row in self.orders if str(row["ORDER_ID"]) in wanted], NOW)


class FakePublisher:
    """EventPublisher, который запоминает события и умеет отказать."""

    def __init__(self) -> None:
        self.events: list[BridgeEvent] = []
        self.is_down = False

    async def publish(self, event: BridgeEvent) -> None:
        if self.is_down:
            raise ConnectionError("broker")
        self.events.append(event)

    def take(self) -> list[str]:
        """Имена накопленных событий; список очищается."""
        names = [event.routing_key for event in self.events]
        self.events.clear()
        return names


class FakePublished:
    """PublishedTrips в памяти."""

    def __init__(self) -> None:
        self.trips: dict[str, PublishedTrip] = {}

    async def get(self, trip_ids: Iterable[str]) -> Mapping[str, PublishedTrip]:
        return {trip_id: self.trips[trip_id] for trip_id in trip_ids if trip_id in self.trips}

    async def open_trip_ids(self) -> frozenset[str]:
        return frozenset(key for key, trip in self.trips.items() if trip.state is TripState.OPEN)

    async def save(self, trip: PublishedTrip) -> None:
        self.trips[trip.trip_id] = trip


class FakeRecords:
    """PublishedRecords в памяти."""

    def __init__(self) -> None:
        self.records: dict[str, PublishedRecord] = {}

    async def get(self, record_ids: Iterable[str]) -> Mapping[str, PublishedRecord]:
        return {key: self.records[key] for key in record_ids if key in self.records}

    async def tracked_ids(self) -> frozenset[str]:
        return frozenset(key for key, record in self.records.items() if record.tracked)

    async def save(self, record: PublishedRecord) -> None:
        self.records[record.record_id] = record
