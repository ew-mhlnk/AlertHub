"""Чистая тестовая БД alerthub_test с применёнными миграциями — для integration, resilience и load (NFR-11).

Нужен PostgreSQL с ролями из infra/postgres/01-roles.sh (например, из Docker Compose) и переменная
ALERTHUB_TEST_ADMIN_URL — адрес суперпользователя, например postgresql://postgres:postgres-local@localhost:25432/postgres.
Рабочая база alerthub не трогается: тесты создают и удаляют отдельную alerthub_test.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator

import asyncpg
import pytest

from helpers.database import TEST_DATABASE, MigratedDatabase, run_alembic, with_credentials


async def _recreate_database(admin_url: str) -> None:
    admin = await asyncpg.connect(admin_url)
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {TEST_DATABASE} OWNER alerthub_owner")
        await admin.execute(f"GRANT CONNECT ON DATABASE {TEST_DATABASE} TO alerthub_app")
    finally:
        await admin.close()
    database_admin = await asyncpg.connect(admin_url.rsplit("/", 1)[0] + f"/{TEST_DATABASE}")
    try:
        await database_admin.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        await database_admin.execute("ALTER SCHEMA public OWNER TO alerthub_owner")
    finally:
        await database_admin.close()


@pytest.fixture(scope="session")
def test_database() -> Iterator[MigratedDatabase]:
    """Пересоздаёт alerthub_test и применяет все миграции."""
    admin_url = os.environ.get("ALERTHUB_TEST_ADMIN_URL", "")
    if not admin_url:
        pytest.fail("Не задана ALERTHUB_TEST_ADMIN_URL: интеграционным тестам нужен PostgreSQL (см. tests/README.md)")
    database = MigratedDatabase(
        admin_url=admin_url,
        owner_url=with_credentials(
            admin_url, "alerthub_owner", os.environ.get("ALERTHUB_OWNER_PASSWORD", "alerthub-owner-local")
        ),
        app_url=with_credentials(
            admin_url, "alerthub_app", os.environ.get("ALERTHUB_APP_PASSWORD", "alerthub-app-local")
        ),
    )
    asyncio.run(_recreate_database(admin_url))
    run_alembic(database, "upgrade", "head")
    yield database


@pytest.fixture
async def owner(test_database: MigratedDatabase) -> AsyncIterator[asyncpg.Connection]:
    """Соединение под ролью-владельцем схемы."""
    connection = await asyncpg.connect(test_database.owner_url)
    yield connection
    await connection.close()


@pytest.fixture
async def app(test_database: MigratedDatabase) -> AsyncIterator[asyncpg.Connection]:
    """Соединение под ролью приложения alerthub_app."""
    connection = await asyncpg.connect(test_database.app_url)
    yield connection
    await connection.close()
