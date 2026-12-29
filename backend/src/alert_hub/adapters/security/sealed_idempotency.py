"""Шифрование сохранённых ответов Idempotency-Key (AGENTS 3, п. 8; 4, п. 25).

В первом ответе бывает секрет: next_token ссылки реакции, ключ нового клиента API, секрет webhook. Повтору он нужен
в исходном виде, а в БД открытым текстом лежать не должен, поэтому тело хранится зашифрованным (AES-GCM).
Ключ шифрования выводится из ALERTHUB_HASH_KEY: отдельной настройки не требуется. После смены этого ключа ссылки
и ключи клиентов API всё равно перестают действовать, поэтому старые ответы читать уже некому, кроме консоли.
"""

import base64
import hashlib
import hmac
import json
import os
from dataclasses import replace

import structlog
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from alert_hub.application.ports.idempotency import (
    ClaimOutcome,
    ClaimResult,
    ClaimTiming,
    IdempotencyClaim,
    IdempotencyStore,
    StoredResponse,
)

logger = structlog.get_logger(__name__)

NONCE_BYTES = 12
KEY_PURPOSE = b"alerthub:idempotency-response"
SEALED_FIELD = "sealed"


class SealedIdempotencyStore:
    """IdempotencyStore поверх другого хранилища: шифрует тело ответа перед записью и расшифровывает для повтора."""

    def __init__(self, store: IdempotencyStore, hash_key: str) -> None:
        self._store = store
        self._cipher = AESGCM(hmac.new(hash_key.encode(), KEY_PURPOSE, hashlib.sha256).digest())

    async def claim(self, claim: IdempotencyClaim, timing: ClaimTiming) -> ClaimResult:
        """Занимает ключ; сохранённый ответ возвращается расшифрованным."""
        result = await self._store.claim(claim, timing)
        if result.outcome is not ClaimOutcome.REPLAY or result.response is None:
            return result
        try:
            return replace(result, response=self._open(claim.owner, claim.key, result.response))
        except InvalidTag:
            # Ответ зашифрован прежним ALERTHUB_HASH_KEY: выполнять запрос второй раз нельзя, отдать нечего.
            logger.warning("idempotent_response_unreadable", owner=claim.owner)
            return ClaimResult(ClaimOutcome.IN_PROGRESS)

    async def complete(self, owner: str, key: str, response: StoredResponse) -> None:
        """Сохраняет первый ответ, тело — зашифрованным."""
        await self._store.complete(owner, key, self._seal(owner, key, response))

    async def release(self, owner: str, key: str) -> None:
        """Освобождает ключ после сбоя сервера."""
        await self._store.release(owner, key)

    def _seal(self, owner: str, key: str, response: StoredResponse) -> StoredResponse:
        if response.body is None:
            return response
        nonce = os.urandom(NONCE_BYTES)
        plain = json.dumps(response.body, ensure_ascii=False).encode()
        sealed = nonce + self._cipher.encrypt(nonce, plain, _binding(owner, key))
        return replace(response, body={SEALED_FIELD: base64.b64encode(sealed).decode()})

    def _open(self, owner: str, key: str, response: StoredResponse) -> StoredResponse:
        body = response.body
        # Ответы, сохранённые до появления шифрования, лежат открытым текстом: они истекут за 24 часа.
        if not isinstance(body, dict) or set(body) != {SEALED_FIELD}:
            return response
        sealed = base64.b64decode(body[SEALED_FIELD])
        plain = self._cipher.decrypt(sealed[:NONCE_BYTES], sealed[NONCE_BYTES:], _binding(owner, key))
        return replace(response, body=json.loads(plain))


def _binding(owner: str, key: str) -> bytes:
    # Шифротекст привязан к своей строке: подставить чужой ответ под другой ключ нельзя.
    return f"{owner}\n{key}".encode()
