"""Порты общих механизмов API для тестов (этап 7): идемпотентность, лимит частоты, вход консоли."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.api_parameters import SqlApiParameters
from alert_hub.adapters.db.idempotency_keys import SqlIdempotencyStore
from alert_hub.api.services import ApiGuards
from alert_hub.application.ports.console_tokens import ConsoleTokenVerifier
from alert_hub.application.ports.idempotency import (
    ClaimOutcome,
    ClaimResult,
    ClaimTiming,
    IdempotencyClaim,
    StoredResponse,
)
from alert_hub.application.ports.rate_limit import ApiParameters, CounterUnavailableError, WindowCount


@dataclass
class _Entry:
    request_hash: str
    created_at: datetime
    expires_at: datetime
    response: StoredResponse | None = None


@dataclass
class IdempotencyInMemory:
    """Те же правила, что у SqlIdempotencyStore (её саму проверяет интеграционный тест)."""

    entries: dict[tuple[str, str], _Entry] = field(default_factory=dict)

    async def claim(self, claim: IdempotencyClaim, timing: ClaimTiming) -> ClaimResult:
        entry = self.entries.get((claim.owner, claim.key))
        abandoned = (
            entry is not None and entry.response is None and entry.created_at <= timing.now - timing.abandon_after
        )
        if entry is None or entry.expires_at <= timing.now or abandoned:
            self.entries[(claim.owner, claim.key)] = _Entry(claim.request_hash, timing.now, timing.now + timing.ttl)
            return ClaimResult(ClaimOutcome.CLAIMED)
        if entry.request_hash != claim.request_hash:
            return ClaimResult(ClaimOutcome.MISMATCH)
        if entry.response is None:
            return ClaimResult(ClaimOutcome.IN_PROGRESS)
        return ClaimResult(ClaimOutcome.REPLAY, entry.response)

    async def complete(self, owner: str, key: str, response: StoredResponse) -> None:
        self.entries[(owner, key)].response = response

    async def release(self, owner: str, key: str) -> None:
        entry = self.entries.get((owner, key))
        if entry is not None and entry.response is None:
            del self.entries[(owner, key)]


@dataclass
class CounterInMemory:
    """Счётчик без окон по времени: тест сам решает, когда «окно» сменилось (reset)."""

    counts: dict[str, int] = field(default_factory=dict)
    unavailable: bool = False
    resets_in_sec: int = 42

    async def increment(self, caller_key: str, window_sec: int) -> WindowCount:
        if self.unavailable:
            raise CounterUnavailableError("redis down")
        self.counts[caller_key] = self.counts.get(caller_key, 0) + 1
        return WindowCount(self.counts[caller_key], self.resets_in_sec)

    def reset(self) -> None:
        self.counts.clear()


@dataclass
class FixedApiParameters:
    rate_limit_per_minute: int = 1000

    async def load(self) -> ApiParameters:
        return ApiParameters(self.rate_limit_per_minute)


def memory_guards(console_tokens: ConsoleTokenVerifier | None = None, rate_limit: int = 1000) -> ApiGuards:
    """Всё в памяти: для unit-тестов HTTP-слоя."""
    return ApiGuards(IdempotencyInMemory(), CounterInMemory(), FixedApiParameters(rate_limit), console_tokens)


def sql_guards(engine: AsyncEngine) -> ApiGuards:
    """Ключи идемпотентности и лимит из справочника — в настоящей БД; счётчик — в памяти (Redis не нужен)."""
    return ApiGuards(SqlIdempotencyStore(engine), CounterInMemory(), SqlApiParameters(engine, 0), None)
