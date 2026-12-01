"""HTTP-отправка webhook подписчику (ТЗ 7.2; AGENTS 4, п. 28). Редиректы не выполняются: защита от SSRF."""

from collections.abc import Mapping

import httpx


class HttpxWebhookSender:
    """Реализация WebhookSender на общем httpx-клиенте с таймаутом."""

    def __init__(self, timeout_sec: float) -> None:
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(timeout_sec), follow_redirects=False)

    async def post(self, url: str, body: bytes, headers: Mapping[str, str]) -> int:
        """Код ответа подписчика."""
        response = await self._client.post(url, content=body, headers=dict(headers))
        return response.status_code

    async def close(self) -> None:
        """Закрывает соединения при остановке воркера."""
        await self._client.aclose()
