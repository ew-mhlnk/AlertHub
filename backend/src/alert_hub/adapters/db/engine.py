"""Создание async-движка SQLAlchemy с ограниченным пулом и таймаутами (AGENTS 9.3)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def build_engine(database_url: str) -> AsyncEngine:
    """Движок PostgreSQL через asyncpg. Таймауты не дают запросу висеть бесконечно."""
    return create_async_engine(
        database_url,
        # Полос consumer телеметрии 8 (ALERTHUB_CONSUMER_LANES) плюс задачи и остальные очереди (AGENTS 4, п. 30).
        pool_size=10,
        max_overflow=10,
        pool_timeout=5,
        pool_pre_ping=True,
        connect_args={"timeout": 5, "command_timeout": 30},
    )
