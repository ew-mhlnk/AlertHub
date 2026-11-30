"""Порт хранилища ключей идемпотентности (ТЗ 7.2; NFR-2; AGENTS 4, п. 25; 9.2)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StoredResponse:
    """Первый ответ на запрос с этим ключом: код и JSON-тело (None — тела нет, например 204)."""

    status_code: int
    body: object | None


class ClaimOutcome(StrEnum):
    """Итог попытки занять ключ."""

    CLAIMED = "claimed"
    """Ключ новый (или истёк, или брошен упавшим запросом) — выполняем запрос."""
    REPLAY = "replay"
    """Запрос уже выполнен — вернуть первый ответ."""
    IN_PROGRESS = "in_progress"
    """Первый запрос с этим ключом ещё выполняется."""
    MISMATCH = "mismatch"
    """Ключ уже использован с другим запросом."""


@dataclass(frozen=True, slots=True)
class IdempotencyClaim:
    """Кто (owner — Caller.key), какой ключ и отпечаток запроса."""

    owner: str
    key: str
    request_hash: str


@dataclass(frozen=True, slots=True)
class ClaimTiming:
    """now — время заявки; ttl — сколько хранится ключ; abandon_after — когда незавершённую заявку можно перехватить."""

    now: datetime
    ttl: timedelta
    abandon_after: timedelta


@dataclass(frozen=True, slots=True)
class ClaimResult:
    """Итог заявки и, для REPLAY, сохранённый ответ."""

    outcome: ClaimOutcome
    response: StoredResponse | None = None


class IdempotencyStore(Protocol):
    """Атомарная заявка на ключ (INSERT ... ON CONFLICT DO NOTHING, без «SELECT, потом INSERT», AGENTS 9.2)."""

    async def claim(self, claim: IdempotencyClaim, timing: ClaimTiming) -> ClaimResult:
        """Занимает ключ или сообщает, почему нельзя."""
        ...

    async def complete(self, owner: str, key: str, response: StoredResponse) -> None:
        """Сохраняет первый ответ."""
        ...

    async def release(self, owner: str, key: str) -> None:
        """Освобождает ключ после сбоя сервера, чтобы клиент мог повторить запрос."""
        ...
