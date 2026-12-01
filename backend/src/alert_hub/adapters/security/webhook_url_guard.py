"""Защита от SSRF для webhooks: только https и только публичные адреса (AGENTS 9.4).

Имя хоста разрешается в IP, и проверяется каждый адрес: «публичное» имя, указывающее на 10.0.0.0/8 или
127.0.0.1, тоже запрещено. Проверка повторяется перед каждой отправкой (DNS мог измениться после создания).
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from alert_hub.application.ports.webhooks import UnsafeWebhookUrlError

HTTPS_PORT = 443


class DnsWebhookUrlGuard:
    """Реализация WebhookUrlGuard. allow_private_networks — только для локального стенда."""

    def __init__(self, allow_private_networks: bool = False) -> None:
        self._allow_private_networks = allow_private_networks

    async def check(self, url: str) -> None:
        """Неподходящий адрес — UnsafeWebhookUrlError."""
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise UnsafeWebhookUrlError("Адрес webhook должен быть https:// без логина и пароля")
        if self._allow_private_networks:
            return
        for address in await _resolve(parts.hostname, parts.port or HTTPS_PORT):
            if not address.is_global or address.is_multicast:
                raise UnsafeWebhookUrlError("Адрес webhook ведёт в локальную или приватную сеть")


async def _resolve(host: str, port: int) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise UnsafeWebhookUrlError(f"Не удалось найти хост {host}") from error
    return [ipaddress.ip_address(str(info[4][0]).split("%", 1)[0]) for info in infos]
