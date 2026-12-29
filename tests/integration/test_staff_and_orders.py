"""Должности, роли и заказы вне рейсов в PostgreSQL (D-15, D-16, D-18)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.alert_types import SqlAlertTypes
from alert_hub.adapters.db.employee_admin import SqlEmployeeAdmin
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.application.ports.console_admin import TmsPosition
from alert_hub.application.ports.employees import EmployeeCard, Employment
from alert_hub.application.ports.tms import TmsOrder
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.models.order_event import OrderState
from helpers.database import MigratedDatabase

NOW = datetime.now(UTC)


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield engine
    await engine.dispose()


def _unit(engine: AsyncEngine) -> SqlIngestionUnitOfWork:
    return SqlIngestionUnitOfWork(engine, "test", timedelta(minutes=1))


async def _employee(engine: AsyncEngine, position: str, active: bool = True) -> UUID:
    async with _unit(engine) as store:
        employee_id = await store.employees.upsert_card(EmployeeCard(f"h-{uuid4()}", "1", "Анна", None, None))
        await store.employees.save_employment(employee_id, Employment(position, active, NOW))
        await store.commit()
    return employee_id


async def _members(engine: AsyncEngine, role: str) -> set[UUID]:
    async with _unit(engine) as store:
        return {item.employee_id for item in await store.recipients.role_members(RecipientRole(role), NOW)}


async def test_role_is_found_by_position_and_personal_row_wins(engine: AsyncEngine, owner: asyncpg.Connection) -> None:
    role, position = f"r{uuid4().hex[:8]}", f"p-{uuid4().hex[:6]}"
    await owner.execute(
        "INSERT INTO recipient_roles (code, title, position_codes) VALUES ($1, 'Бухгалтер', $2)", role, [position]
    )
    works, on_leave = await _employee(engine, position), await _employee(engine, position)
    await _employee(engine, position, active=False)
    assert await _members(engine, role) == {works, on_leave}
    # Своя строка в «Дежурствах» сильнее должности: срок её действия прошёл — алерты не приходят.
    await owner.execute(
        "INSERT INTO role_assignments (role, employee_id, valid_to) VALUES ($1, $2, $3)",
        role, on_leave, NOW - timedelta(days=1),
    )  # fmt: skip
    assert await _members(engine, role) == {works}


async def test_order_keeps_manager_and_ignores_older_state(engine: AsyncEngine) -> None:
    manager, order_id = await _employee(engine, "18"), f"o-{uuid4().hex[:8]}"
    async with _unit(engine) as store:
        assert await store.tms_orders.save(TmsOrder(order_id, OrderState.WAITING, manager, NOW))
        older = TmsOrder(order_id, OrderState.WAITING, None, NOW - timedelta(minutes=1))
        assert not await store.tms_orders.save(older)
        # В событии «заказ ушёл в рейс» менеджера нет, но прежний остаётся.
        assert await store.tms_orders.save(TmsOrder(order_id, OrderState.IN_TRIP, None, NOW + timedelta(minutes=1)))
        assert await store.recipients.order_manager(order_id) == manager
        saved = await store.tms_orders.find(order_id)
        assert saved is not None and (saved.state, saved.manager_id) == (OrderState.IN_TRIP, manager)
        assert await store.tms_orders.find("нет такого") is None
        assert not await store.tms_orders.is_in_open_trip(order_id)
        await store.commit()


async def test_order_of_open_trip_is_found(engine: AsyncEngine, owner: asyncpg.Connection) -> None:
    order_id = f"o-{uuid4().hex[:8]}"
    trip_id = await owner.fetchval(
        "INSERT INTO trips (tms_trip_id, status, planned_start, snapshot_version) "
        "VALUES ($1, 'open', now(), now()) RETURNING id",
        order_id,
    )
    await owner.execute(
        "INSERT INTO trip_legs (trip_id, tms_leg_id, tms_order_id, sequence, is_reefer) VALUES ($1, '1', $2, 1, true)",
        trip_id, order_id,
    )  # fmt: skip
    async with _unit(engine) as store:
        assert await store.tms_orders.is_in_open_trip(order_id)
    await owner.execute("UPDATE trips SET status = 'closed' WHERE id = $1", trip_id)
    async with _unit(engine) as store:
        assert not await store.tms_orders.is_in_open_trip(order_id)


async def test_working_hours_come_with_alert_type(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        types = await SqlAlertTypes(connection).load_active()
    hours = types["TECH-TRIP-DATES"].working_hours
    assert hours is not None and hours.timezone == "Europe/Minsk"
    assert types["FR-2"].working_hours is None


async def test_positions_show_latest_title_and_working_employees(engine: AsyncEngine) -> None:
    code = f"p-{uuid4().hex[:6]}"
    people = [("Бухгалтер", True, 0), ("Главный бухгалтер", True, 1), (None, True, 2), ("Уволенный", False, 3)]
    async with _unit(engine) as store:
        for title, active, days in people:
            employee_id = await store.employees.upsert_card(EmployeeCard(f"h-{uuid4()}", "1", "Анна", None, None))
            employment = Employment(code, active, NOW + timedelta(days=days), title)
            await store.employees.save_employment(employee_id, employment)
        await store.commit()
    async with engine.connect() as connection:
        positions = await SqlEmployeeAdmin(connection).positions()
    assert [item for item in positions if item.code == code] == [TmsPosition(code, "Главный бухгалтер", 3)]
