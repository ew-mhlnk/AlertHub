"""Перевод ответа внешнего HTTP API канала в итог попытки (FR-51; AGENTS 9.3).

Временные сбои (сеть, таймаут, 429, 5xx) повторяются по графику пауз; постоянные (неверный адрес, 4xx)
не повторяются, а сразу переводят на резервный канал. В ошибку пишется только код, без тела ответа:
в нём могут быть персональные данные.
"""

import httpx

from alert_hub.application.ports.notification_channel import DeliveryResult
from alert_hub.domain.notifications.delivery import DeliveryStatus

TOO_MANY_REQUESTS = 429
CLIENT_ERROR_FROM = 400
SERVER_ERROR_FROM = 500
DELIVERED = DeliveryResult(DeliveryStatus.DELIVERED)


def from_status_code(status_code: int) -> DeliveryResult:
    """2xx — доставлено; 429 и 5xx — временный сбой; прочие 4xx — постоянный."""
    if status_code < CLIENT_ERROR_FROM:
        return DELIVERED
    if status_code == TOO_MANY_REQUESTS or status_code >= SERVER_ERROR_FROM:
        return DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, f"http_{status_code}")
    return DeliveryResult(DeliveryStatus.PERMANENT_FAILURE, f"http_{status_code}")


def from_transport_error(error: httpx.HTTPError) -> DeliveryResult:
    """Сеть или таймаут — всегда временный сбой: адресат ни при чём."""
    return DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, type(error).__name__)


def http_client(timeout_sec: float) -> httpx.AsyncClient:
    """Клиент канала с явными таймаутами и ограниченным пулом соединений (AGENTS 9.3)."""
    limits = httpx.Limits(max_connections=20, max_keepalive_connections=10)
    return httpx.AsyncClient(timeout=httpx.Timeout(timeout_sec, connect=min(timeout_sec, 5.0)), limits=limits)
