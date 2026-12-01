"""Отправка внешнего «пульса» по HTTP (AGENTS 4, п. 26).

Адрес — ALERTHUB_HEARTBEAT_URL: например, «dead man's switch» внешнего мониторинга (healthchecks.io,
Alertmanager через Pushgateway, Uptime Kuma push). Запрос — POST без тела; любой ответ, кроме 2xx, — сбой.
"""

import httpx


class HttpHeartbeatSender:
    """Реализация HeartbeatSender."""

    def __init__(self, http: httpx.AsyncClient, url: str) -> None:
        self._http = http
        self._url = url

    async def send(self) -> None:
        """POST на адрес пульса; редиректы не выполняются."""
        response = await self._http.post(self._url)
        response.raise_for_status()
