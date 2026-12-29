"""Привязки сотрудников в PostgreSQL: точечная отвязка и гонка двух дублей номера (ТЗ 5.9; AGENTS 9.2)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.admin_unit_of_work import SqlAdminUnitOfWork
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.application.ports.console_admin import EmployeeNotFoundError
from alert_hub.application.ports.employees import EmployeeCard
from alert_hub.application.use_cases.console_employees import UnlinkEmployeeIdentity
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.journal.timeline import Actor, ActorType
from alert_hub.domain.models.enums import IdentitySystem
from helpers.database import MigratedDatabase

ADMIN = Actor(ActorType.USER, "admin-1")
TMS = IdentitySystem.TMS


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield engine
    await engine.dispose()


def _unit(engine: AsyncEngine) -> SqlIngestionUnitOfWork:
    return SqlIngestionUnitOfWork(engine, "test", timedelta(minutes=1))


async def _employee(engine: AsyncEngine, *tms_ids: str) -> UUID:
    async with _unit(engine) as store:
        employee_id = await store.employees.upsert_card(EmployeeCard(f"h-{uuid4()}", "1", "Анна", None, None))
        for tms_id in tms_ids:
            await store.employees.link_identity(employee_id, TMS, tms_id)
        await store.commit()
    return employee_id


def _ids(employee: Employee) -> list[str]:
    return sorted(item.external_id for item in employee.identities)


async def test_unlink_removes_only_named_id(engine: AsyncEngine) -> None:
    right, wrong = f"a-{uuid4()}", f"b-{uuid4()}"
    employee_id = await _employee(engine, right, wrong)
    unlink = UnlinkEmployeeIdentity(lambda: SqlAdminUnitOfWork(engine))
    with pytest.raises(EmployeeNotFoundError):
        await unlink.execute(employee_id, TMS, ADMIN, "нет-такого")
    assert _ids(await unlink.execute(employee_id, TMS, ADMIN, wrong)) == [right]
    assert _ids(await unlink.execute(employee_id, TMS, ADMIN)) == []


async def test_concurrent_trips_with_same_new_tabn_see_each_other(engine: AsyncEngine) -> None:
    # Второй рейс ждёт первого и видит уже занятый номер, а не «номер свободен».
    tabn_hash = f"h-{uuid4()}"

    async def second() -> Employee | None:
        async with _unit(engine) as store:
            return await store.employees.find_by_tabn(tabn_hash)

    async with _unit(engine) as store:
        assert await store.employees.find_by_tabn(tabn_hash) is None
        waiting = asyncio.create_task(second())
        await asyncio.sleep(0.3)
        assert not waiting.done()
        employee_id = await store.employees.upsert_card(EmployeeCard(tabn_hash, "1", "Анна", None, None))
        await store.employees.link_identity(employee_id, TMS, f"c-{uuid4()}")
        await store.commit()
    found = await asyncio.wait_for(waiting, timeout=5)
    assert found is not None and found.id == employee_id and len(found.identities) == 1
