"""Idempotency-Key в слое HTTP: отпечаток запроса и заявка на ключ (ТЗ 7.2; NFR-2; AGENTS 4, п. 25).

Как это работает:
1. require_access (api/auth.py) после проверки прав, а для реакции по ссылке — роутер reaction_links вызывает
   claim_idempotency_key: ключ занимается до работы обработчика, а повтор сразу получает первый ответ
   (исключение IdempotentReplay, ответ — в api/errors.py).
2. Middleware api/middleware/idempotency.py после обработчика сохраняет ответ под ключом.
"""

import hashlib

from fastapi import Request

from alert_hub.application.ports.idempotency import IdempotencyClaim
from alert_hub.application.use_cases.begin_idempotent_request import BeginIdempotentRequest

HEADER = "Idempotency-Key"
MIN_KEY_LENGTH, MAX_KEY_LENGTH = 8, 128
STATE_FIELD = "idempotency_claim"
"""Поле request.state, по которому middleware узнаёт, что ответ нужно сохранить."""


class InvalidIdempotencyKeyError(Exception):
    """Ключ короче 8 или длиннее 128 символов: ответ 400."""


async def claim_idempotency_key(request: Request, owner: str, begin: BeginIdempotentRequest) -> None:
    """Для POST с заголовком Idempotency-Key занимает ключ автора. Без заголовка ничего не делает.

    owner — устойчивый ключ автора: Caller.key или, для реакции по ссылке, ключ самой ссылки.
    """
    key = request.headers.get(HEADER)
    if request.method != "POST" or key is None:
        return
    if not MIN_KEY_LENGTH <= len(key) <= MAX_KEY_LENGTH:
        raise InvalidIdempotencyKeyError(f"Idempotency-Key — от {MIN_KEY_LENGTH} до {MAX_KEY_LENGTH} символов")
    claim = IdempotencyClaim(owner=owner, key=key, request_hash=await _request_hash(request))
    await begin.execute(claim)
    setattr(request.state, STATE_FIELD, claim)


async def _request_hash(request: Request) -> str:
    # Адрес входит в отпечаток: тот же ключ на другой ресурс — это другой запрос, а не повтор.
    digest = hashlib.sha256()
    digest.update(request.method.encode())
    digest.update(b"\n" + request.url.path.encode() + b"?" + request.url.query.encode() + b"\n")
    digest.update(await request.body())
    return digest.hexdigest()
