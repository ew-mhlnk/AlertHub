"""GET /metrics для Prometheus (NFR-8; AGENTS 4, п. 32). Не требует ключа API: Prometheus — не клиент /api/v1.

Если задан ALERTHUB_METRICS_TOKEN, запрос должен нести Authorization: Bearer <токен>; сравнение — за
постоянное время. Без токена эндпоинт закрывают сетью (доступ только из сети мониторинга).
"""

import hmac

from fastapi import APIRouter, Request, Response

from alert_hub.adapters.observability.prometheus_text import CONTENT_TYPE, render
from alert_hub.api.errors import error_response
from alert_hub.api.metrics_service import MetricsService

router = APIRouter(tags=["health"])


@router.get("/metrics", operation_id="getMetrics", response_class=Response)
async def metrics(request: Request) -> Response:
    """Снимок метрик в текстовом формате Prometheus."""
    service: MetricsService = request.app.state.metrics
    if service.token is not None and not _authorized(request, service.token):
        return error_response(401, "unauthorized", "Нужен Authorization: Bearer с токеном метрик")
    return Response(content=render(await service.collect.execute()), media_type=CONTENT_TYPE)


def _authorized(request: Request, token: str) -> bool:
    supplied = request.headers.get("Authorization", "")
    return hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode())
