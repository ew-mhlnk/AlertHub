"""Сохранённые ответы Idempotency-Key лежат зашифрованными: в них бывают next_token и ключи API (AGENTS 3, п. 8)."""

import json
from datetime import UTC, datetime, timedelta

from alert_hub.adapters.security.sealed_idempotency import SealedIdempotencyStore
from alert_hub.application.ports.idempotency import ClaimOutcome, ClaimTiming, IdempotencyClaim, StoredResponse
from helpers.api_guards import IdempotencyInMemory

TIMING = ClaimTiming(datetime(2026, 11, 30, tzinfo=UTC), timedelta(hours=24), timedelta(minutes=2))
CLAIM = IdempotencyClaim("reaction_link:abc", "key-00000001", "hash")
ANSWER = StoredResponse(200, {"next_token": "secret-token", "текст": "да"})


async def _completed(memory: IdempotencyInMemory, answer: StoredResponse = ANSWER) -> SealedIdempotencyStore:
    store = SealedIdempotencyStore(memory, "hash-key")
    assert (await store.claim(CLAIM, TIMING)).outcome is ClaimOutcome.CLAIMED
    await store.complete(CLAIM.owner, CLAIM.key, answer)
    return store


async def test_secret_is_not_stored_in_clear_but_is_replayed() -> None:
    memory = IdempotencyInMemory()
    store = await _completed(memory)
    [entry] = memory.entries.values()
    assert entry.response is not None and "secret-token" not in json.dumps(entry.response.body)
    replay = await store.claim(CLAIM, TIMING)
    assert (replay.outcome, replay.response) == (ClaimOutcome.REPLAY, ANSWER)


async def test_empty_body_and_old_plain_answers_still_work() -> None:
    empty = await _completed(IdempotencyInMemory(), StoredResponse(204, None))
    assert (await empty.claim(CLAIM, TIMING)).response == StoredResponse(204, None)
    memory = IdempotencyInMemory()
    await memory.claim(CLAIM, TIMING)
    await memory.complete(CLAIM.owner, CLAIM.key, ANSWER)  # сохранён до появления шифрования
    assert (await SealedIdempotencyStore(memory, "hash-key").claim(CLAIM, TIMING)).response == ANSWER


async def test_answer_sealed_with_other_key_is_not_executed_again() -> None:
    memory = IdempotencyInMemory()
    await _completed(memory)
    rotated = await SealedIdempotencyStore(memory, "new-hash-key").claim(CLAIM, TIMING)
    assert (rotated.outcome, rotated.response) == (ClaimOutcome.IN_PROGRESS, None)


async def test_release_frees_the_key() -> None:
    store = SealedIdempotencyStore(IdempotencyInMemory(), "hash-key")
    await store.claim(CLAIM, TIMING)
    await store.release(CLAIM.owner, CLAIM.key)
    assert (await store.claim(CLAIM, TIMING)).outcome is ClaimOutcome.CLAIMED
