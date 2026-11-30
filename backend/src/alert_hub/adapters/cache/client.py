"""Создание клиента Redis с таймаутами (AGENTS 9.3). Используется только redis.asyncio."""

from redis.asyncio import Redis


def build_redis(redis_url: str) -> Redis:
    """Клиент Redis с явными таймаутами соединения и чтения."""
    client: Redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2, max_connections=20)
    return client
