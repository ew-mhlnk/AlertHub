"""Окружение Alembic: миграции идут через async-движок под ролью-владельцем схемы."""

import asyncio
import os

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine


def _database_url() -> str:
    url = os.environ.get("ALERTHUB_MIGRATIONS_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("Не задана переменная окружения ALERTHUB_MIGRATIONS_DATABASE_URL")
    return url


def _run_sync(connection: Connection) -> None:
    # Каждая миграция — в своей транзакции: упавшая миграция не оставляет схему наполовину изменённой.
    context.configure(connection=connection, target_metadata=None, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def _run_online() -> None:
    engine = create_async_engine(_database_url())
    async with engine.connect() as connection:
        await connection.run_sync(_run_sync)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline-режим не поддерживается: миграции применяются к живой БД")
asyncio.run(_run_online())
