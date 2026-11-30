"""Открытые ключи корпоративного SSO (JWKS) с кэшем (AGENTS 1; 9.3).

Ключи читаются асинхронно через httpx (встроенный PyJWKClient ходит синхронно — это запрещено, AGENTS 3, п. 1).
Неизвестный kid — повод перечитать JWKS: IdP мог сменить ключ подписи. Чтобы поддельные токены с выдуманным kid
не заставляли ходить в IdP на каждый запрос, перечитываем не чаще refresh_min_interval_sec.
"""

import asyncio
import time

import httpx
from jwt import PyJWK, PyJWKSet
from jwt.exceptions import PyJWKSetError

from alert_hub.application.ports.console_tokens import InvalidConsoleTokenError


class JwksCache:
    """Ключи подписи по kid."""

    def __init__(self, http: httpx.AsyncClient, jwks_url: str, refresh_min_interval_sec: float = 60.0) -> None:
        self._http = http
        self._jwks_url = jwks_url
        self._refresh_min_interval_sec = refresh_min_interval_sec
        self._keys: dict[str, PyJWK] = {}
        self._fetched_at: float | None = None
        self._lock = asyncio.Lock()

    async def key_for(self, kid: str) -> PyJWK:
        """Ключ с этим kid; нет такого ключа или IdP недоступен — InvalidConsoleTokenError."""
        if kid not in self._keys:
            await self._refresh_if_allowed()
        key = self._keys.get(kid)
        if key is None:
            raise InvalidConsoleTokenError("Неизвестный ключ подписи")
        return key

    async def _refresh_if_allowed(self) -> None:
        async with self._lock:
            fetched_recently = (
                self._fetched_at is not None and time.monotonic() - self._fetched_at < self._refresh_min_interval_sec
            )
            if fetched_recently:
                return
            self._keys = await self._fetch()
            self._fetched_at = time.monotonic()

    async def _fetch(self) -> dict[str, PyJWK]:
        try:
            response = await self._http.get(self._jwks_url)
            response.raise_for_status()
            key_set = PyJWKSet.from_dict(response.json())
        except (httpx.HTTPError, ValueError, PyJWKSetError) as error:
            raise InvalidConsoleTokenError("Ключи SSO недоступны") from error
        return {key.key_id: key for key in key_set.keys if key.key_id is not None}
