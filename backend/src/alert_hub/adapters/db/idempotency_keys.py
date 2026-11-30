"""PostgreSQL: ключи идемпотентности (ТЗ 7.2; NFR-2; AGENTS 4, п. 25; 9.2).

Заявка — одна атомарная вставка ON CONFLICT DO NOTHING. Если ключ занят, истёкшую или брошенную заявку
перехватывает UPDATE с тем же условием в WHERE: из двух одновременных перехватов успеет только один.
Просроченные строки удаляет плановая задача сроков хранения (этап 7.3).
"""

import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from alert_hub.application.ports.idempotency import (
    ClaimOutcome,
    ClaimResult,
    ClaimTiming,
    IdempotencyClaim,
    StoredResponse,
)

_INSERT = text(
    "INSERT INTO idempotency_keys (client_id, key, request_hash, created_at, expires_at) "
    "VALUES (:owner, :key, :request_hash, :now, :expires_at) ON CONFLICT DO NOTHING RETURNING key"
)
_TAKE_OVER = text(
    "UPDATE idempotency_keys SET request_hash = :request_hash, response_status = NULL, response_body = NULL, "
    "  created_at = :now, expires_at = :expires_at "
    "WHERE client_id = :owner AND key = :key "
    "  AND (expires_at <= :now OR (response_status IS NULL AND created_at <= :abandoned_before)) "
    "RETURNING key"
)
_READ = text(
    "SELECT request_hash, response_status, response_body::text AS response_body "
    "FROM idempotency_keys WHERE client_id = :owner AND key = :key"
)
_COMPLETE = text(
    "UPDATE idempotency_keys SET response_status = :status, response_body = CAST(:body AS jsonb) "
    "WHERE client_id = :owner AND key = :key"
)
_RELEASE = text("DELETE FROM idempotency_keys WHERE client_id = :owner AND key = :key AND response_status IS NULL")


class SqlIdempotencyStore:
    """Реализация IdempotencyStore: короткая транзакция на каждый шаг."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def claim(self, claim: IdempotencyClaim, timing: ClaimTiming) -> ClaimResult:
        """Занимает ключ или возвращает причину, почему нельзя."""
        values = {
            "owner": claim.owner,
            "key": claim.key,
            "request_hash": claim.request_hash,
            "now": timing.now,
            "expires_at": timing.now + timing.ttl,
            "abandoned_before": timing.now - timing.abandon_after,
        }
        async with self._engine.begin() as connection:
            if (await connection.execute(_INSERT, values)).first() is not None:
                return ClaimResult(ClaimOutcome.CLAIMED)
            if (await connection.execute(_TAKE_OVER, values)).first() is not None:
                return ClaimResult(ClaimOutcome.CLAIMED)
            return await _existing(connection, claim)

    async def complete(self, owner: str, key: str, response: StoredResponse) -> None:
        """Сохраняет первый ответ."""
        body = None if response.body is None else json.dumps(response.body, ensure_ascii=False)
        values = {"owner": owner, "key": key, "status": response.status_code, "body": body}
        async with self._engine.begin() as connection:
            await connection.execute(_COMPLETE, values)

    async def release(self, owner: str, key: str) -> None:
        """Удаляет незавершённую заявку."""
        async with self._engine.begin() as connection:
            await connection.execute(_RELEASE, {"owner": owner, "key": key})


async def _existing(connection: AsyncConnection, claim: IdempotencyClaim) -> ClaimResult:
    row = (await connection.execute(_READ, {"owner": claim.owner, "key": claim.key})).first()
    if row is None:
        # Ключ освободили между вставкой и чтением (сбой первого запроса): клиент просто повторит.
        return ClaimResult(ClaimOutcome.IN_PROGRESS)
    if row.request_hash != claim.request_hash:
        return ClaimResult(ClaimOutcome.MISMATCH)
    if row.response_status is None:
        return ClaimResult(ClaimOutcome.IN_PROGRESS)
    body = None if row.response_body is None else json.loads(row.response_body)
    return ClaimResult(ClaimOutcome.REPLAY, StoredResponse(row.response_status, body))
