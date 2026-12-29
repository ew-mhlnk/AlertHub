"""Сортировка списков API по любому столбцу на настоящей БД: порядок сквозной по страницам, пустые значения в конце."""

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from enum import StrEnum
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.console_users import SqlDeliveryReports
from alert_hub.adapters.db.dlq_admin import SqlDlqAdmin
from alert_hub.adapters.db.employee_admin import SqlEmployeeAdmin
from alert_hub.adapters.db.engine import build_engine
from alert_hub.api.pagination import InvalidCursorError, encode_cursor, page_request
from alert_hub.application.ports.admin import DlqSort
from alert_hub.application.ports.alert_queries import AlertFilter, AlertSort
from alert_hub.application.ports.console_admin import EmployeeQuery, EmployeeSort, WebhookDeliverySort
from alert_hub.application.ports.pages import Page, PageRequest, SortOrder
from helpers.database import MigratedDatabase
from helpers.escalation_db import ShiftedClock, create_ladder, open_ladder_alert

type ReadPage[Item] = Callable[[PageRequest], Awaitable[Page[Item]]]


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    built: AsyncEngine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield built
    await built.dispose()


async def _pages[Item](read: ReadPage[Item], order: SortOrder, limit: int = 1) -> list[Item]:
    """Весь список страницами; курсор проходит через HTTP-вид, как у клиента."""
    items: list[Item] = []
    cursor: str | None = None
    while True:
        page = await read(page_request(cursor, limit, order))
        items += page.items
        cursor = encode_cursor(page.next_cursor)
        if cursor is None:
            return items


async def _three_alerts(owner: asyncpg.Connection, engine: AsyncEngine) -> tuple[AlertFilter, list[UUID]]:
    """Три алерта одного типа: важность high, low, critical; заказы «Б-2», нет, «а-1»."""
    ladder = await create_ladder(owner)
    ids = []
    for minutes, severity, order_id in ((3, "high", "Б-2"), (2, "low", None), (1, "critical", "а-1")):
        alert_id = await open_ladder_alert(engine, ladder, ShiftedClock(timedelta(minutes=minutes)))
        await owner.execute(
            "UPDATE alerts SET severity = $2, status = 'resolved', "
            "criteria_snapshot = jsonb_set(criteria_snapshot, '{tms_order_id}', COALESCE(to_jsonb($3::text), 'null')) "
            "WHERE id = $1", alert_id, severity, order_id,
        )  # fmt: skip
        ids.append(alert_id)
    return AlertFilter(type_code=ladder.code), ids


async def test_alerts_sort_across_pages_with_empty_values_last(owner: asyncpg.Connection, engine: AsyncEngine) -> None:
    alert_filter, (high, low, critical) = await _three_alerts(owner, engine)
    expected = {
        (AlertSort.SEVERITY, True): [critical, high, low],
        (AlertSort.SEVERITY, False): [low, high, critical],
        (AlertSort.TMS_ORDER_ID, False): [critical, high, low],
        (AlertSort.TMS_ORDER_ID, True): [high, critical, low],
        (AlertSort.TRIGGERED_AT, False): [high, low, critical],
    }
    queries = SqlAlertQueries(engine)
    for (field, descending), ids in expected.items():
        items = await _pages(lambda page: queries.list_alerts(alert_filter, page), SortOrder(field.value, descending))
        assert [item.alert.id for item in items] == ids, (field, descending)

    by_order = await queries.list_alerts(AlertFilter(type_code=alert_filter.type_code, tms_order_id="Б-2"),
                                         PageRequest(None, 10))  # fmt: skip
    assert [item.alert.id for item in by_order.items] == [high]


async def test_cursor_of_other_sort_is_rejected() -> None:
    severity = SortOrder("severity", True)
    page = page_request(None, 1, severity)
    assert page.order == severity
    cursor = "eyJ2YWx1ZSI6ICIzIn0"  # {"value": "3"} без сортировки и id
    for order in (None, severity):
        with pytest.raises(InvalidCursorError):
            page_request(cursor, 1, order)


async def _check_every_sort[Item](read: ReadPage[Item], fields: type[StrEnum], key: Callable[[Item], object]) -> None:
    for field in fields:
        for descending in (False, True):
            order = SortOrder(field.value, descending)
            whole = [key(item) for item in await _pages(read, order, limit=200)]
            assert len(whole) >= 3 and len(set(whole)) == len(whole), order
            assert [key(item) for item in await _pages(read, order, limit=2)] == whole, order


async def _add_delivery(owner: asyncpg.Connection, subscription: UUID, attempt: int) -> None:
    arguments = {
        "scope": "webhook_delivery",
        "subscription_id": str(subscription),
        "body": json.dumps({"event_type": f"alert.{attempt}"}),
    }
    await owner.execute(
        "INSERT INTO scheduled_jobs (kind, run_at, arguments, attempt, status) "
        "VALUES ('send_webhook', now(), $1, $2, 'done')", json.dumps(arguments), attempt,
    )  # fmt: skip


async def test_every_sort_of_admin_lists_pages_without_gaps(owner: asyncpg.Connection, engine: AsyncEngine) -> None:
    marker, subscription = f"Сорт{uuid4().hex[:8]}", uuid4()
    for number in range(3):
        await owner.execute("INSERT INTO employees (tabn_hash, full_name, muted_channels) VALUES ($1, $1, $2)",
                            f"{marker} {number}", ["mail"][: number % 2])  # fmt: skip
        await owner.execute(
            "INSERT INTO dlq_messages (source, routing_key, error, body) VALUES ($1, 'q', 'ошибка', $2)", marker, b"{}"
        )
        await _add_delivery(owner, subscription, number)
    async with engine.connect() as connection:
        employees, dlq, reports = SqlEmployeeAdmin(connection), SqlDlqAdmin(connection), SqlDeliveryReports(connection)
        await _check_every_sort(lambda page: employees.search(EmployeeQuery(marker, (), page)), EmployeeSort,
                                lambda item: item.id)  # fmt: skip
        await _check_every_sort(lambda page: dlq.list_messages(None, page), DlqSort, lambda item: item.id)
        await _check_every_sort(lambda page: reports.webhook_deliveries(subscription, page), WebhookDeliverySort,
                                lambda item: item.id)  # fmt: skip
        names = await _pages(lambda page: employees.search(EmployeeQuery(marker, (), page)),
                             SortOrder(EmployeeSort.FULL_NAME.value, True))  # fmt: skip
    assert [item.full_name for item in names] == [f"{marker} {number}" for number in (2, 1, 0)]


async def test_every_alert_sort_runs(owner: asyncpg.Connection, engine: AsyncEngine) -> None:
    alert_filter, _ids = await _three_alerts(owner, engine)
    queries = SqlAlertQueries(engine)
    await _check_every_sort(lambda page: queries.list_alerts(alert_filter, page), AlertSort, lambda item: item.alert.id)
