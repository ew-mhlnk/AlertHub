"""Начало запроса с Idempotency-Key: занять ключ или вернуть первый ответ (ТЗ 7.2; NFR-2; AGENTS 4, п. 25).

Ключи хранятся в PostgreSQL, а не в Redis: потеря Redis не должна давать дубли.
"""

from datetime import timedelta

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.idempotency import (
    ClaimOutcome,
    ClaimTiming,
    IdempotencyClaim,
    IdempotencyStore,
    StoredResponse,
)

KEY_TTL = timedelta(hours=24)
"""Срок хранения ключа (п. 23: ключи идемпотентности — 24 часа)."""
ABANDON_AFTER = timedelta(minutes=2)
"""Заявка без ответа дольше этого — брошена упавшим процессом, её можно перехватить.
Запрос API не длится столько: самый долгий внешний вызов — проверка документов с таймаутом 3 с."""


class IdempotencyKeyReusedError(Exception):
    """Ключ уже использован с другим телом или адресом: ответ 422 idempotency_key_reused."""


class RequestInProgressError(Exception):
    """Первый запрос с этим ключом ещё выполняется: ответ 409 request_in_progress."""


class IdempotentReplay(Exception):  # noqa: N818 — это не ошибка, а сигнал «вернуть сохранённый ответ».
    """Запрос с этим ключом уже выполнен: API возвращает сохранённый первый ответ."""

    def __init__(self, response: StoredResponse) -> None:
        super().__init__("Повтор запроса с тем же Idempotency-Key")
        self.response = response


class BeginIdempotentRequest:
    """Занимает ключ до выполнения запроса."""

    def __init__(self, store: IdempotencyStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    async def execute(self, claim: IdempotencyClaim) -> None:
        """Ключ занят — запрос выполняется дальше. Иначе: IdempotentReplay, RequestInProgressError,
        IdempotencyKeyReusedError."""
        timing = ClaimTiming(self._clock.now(), KEY_TTL, ABANDON_AFTER)
        result = await self._store.claim(claim, timing)
        if result.outcome is ClaimOutcome.CLAIMED:
            return
        if result.outcome is ClaimOutcome.MISMATCH:
            raise IdempotencyKeyReusedError("Idempotency-Key уже использован с другим запросом")
        if result.outcome is ClaimOutcome.IN_PROGRESS or result.response is None:
            raise RequestInProgressError("Запрос с этим Idempotency-Key ещё выполняется")
        raise IdempotentReplay(result.response)
