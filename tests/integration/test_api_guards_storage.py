"""Хранилища общих механизмов API на настоящих PostgreSQL и Redis (ТЗ 7.2; NFR-2; AGENTS 4, п. 25; 9.2).

Ключ идемпотентности занимается атомарно: из одновременных запросов с одним ключом выполняется ровно один.
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.cache.rate_limiter import RedisRequestCounter
from alert_hub.adapters.db.api_parameters import SqlApiParameters
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.idempotency_keys import SqlIdempotencyStore
from alert_hub.application.ports.idempotency import ClaimOutcome, ClaimTiming, IdempotencyClaim, StoredResponse
from alert_hub.application.ports.rate_limit import CounterUnavailableError
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import REDIS_URL, clear_redis

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
TIMING = ClaimTiming(NOW, timedelta(hours=24), timedelta(minutes=2))


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    yield engine
    await engine.dispose()


def _claim(key: str, request_hash: str = "hash-a", owner: str = "api_client:one") -> IdempotencyClaim:
    return IdempotencyClaim(owner, key, request_hash)


async def test_claim_replay_mismatch_and_release(engine: AsyncEngine) -> None:
    store = SqlIdempotencyStore(engine)
    assert (await store.claim(_claim("k-replay"), TIMING)).outcome is ClaimOutcome.CLAIMED
    assert (await store.claim(_claim("k-replay"), TIMING)).outcome is ClaimOutcome.IN_PROGRESS
    await store.complete("api_client:one", "k-replay", StoredResponse(200, {"ok": True, "текст": "да"}))
    replay = await store.claim(_claim("k-replay"), TIMING)
    assert (replay.outcome, replay.response) == (ClaimOutcome.REPLAY, StoredResponse(200, {"ok": True, "текст": "да"}))
    assert (await store.claim(_claim("k-replay", "hash-b"), TIMING)).outcome is ClaimOutcome.MISMATCH
    assert (await store.claim(_claim("k-replay", owner="api_client:two"), TIMING)).outcome is ClaimOutcome.CLAIMED
    await store.claim(_claim("k-release"), TIMING)
    await store.release("api_client:one", "k-release")
    assert (await store.claim(_claim("k-release", "hash-b"), TIMING)).outcome is ClaimOutcome.CLAIMED


async def test_empty_body_is_replayed_as_none(engine: AsyncEngine) -> None:
    store = SqlIdempotencyStore(engine)
    await store.claim(_claim("k-204"), TIMING)
    await store.complete("api_client:one", "k-204", StoredResponse(204, None))
    assert (await store.claim(_claim("k-204"), TIMING)).response == StoredResponse(204, None)


async def test_expired_and_abandoned_claims_are_taken_over(engine: AsyncEngine) -> None:
    store = SqlIdempotencyStore(engine)
    await store.claim(_claim("k-old"), TIMING)
    await store.complete("api_client:one", "k-old", StoredResponse(200, {}))
    next_day = ClaimTiming(NOW + timedelta(hours=25), TIMING.ttl, TIMING.abandon_after)
    assert (await store.claim(_claim("k-old", "hash-new"), next_day)).outcome is ClaimOutcome.CLAIMED
    await store.claim(_claim("k-stuck"), TIMING)
    later = ClaimTiming(NOW + timedelta(minutes=3), TIMING.ttl, TIMING.abandon_after)
    assert (await store.claim(_claim("k-stuck"), later)).outcome is ClaimOutcome.CLAIMED


async def test_concurrent_claims_give_exactly_one_winner(engine: AsyncEngine) -> None:
    store = SqlIdempotencyStore(engine)
    results = await asyncio.gather(*(store.claim(_claim("k-race"), TIMING) for _ in range(10)))
    outcomes = sorted(result.outcome.value for result in results)
    assert outcomes == ["claimed"] + ["in_progress"] * 9


async def test_rate_limit_parameter_comes_from_migration(engine: AsyncEngine) -> None:
    assert (await SqlApiParameters(engine, 0).load()).rate_limit_per_minute == 600


async def test_redis_counter_counts_within_window() -> None:
    await clear_redis()
    redis = Redis.from_url(REDIS_URL)
    try:
        counter = RedisRequestCounter(redis)
        first = await counter.increment("api_client:one", 60)
        second = await counter.increment("api_client:one", 60)
        other = await counter.increment("user:someone", 60)
    finally:
        await redis.aclose()
    assert (first.count, second.count, other.count) == (1, 2, 1)
    assert 0 < second.resets_in_sec <= 60


async def test_redis_counter_reports_unavailable_redis() -> None:
    redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.5)
    try:
        with pytest.raises(CounterUnavailableError):
            await RedisRequestCounter(redis).increment("api_client:one", 60)
    finally:
        await redis.aclose()
