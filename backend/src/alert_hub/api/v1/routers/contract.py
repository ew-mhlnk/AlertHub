"""Контракт API для разработчиков: GET /api/v1/openapi.yaml — тот самый contracts/openapi.yaml (AGENTS 2).

Открыт без входа: в контракте нет секретов, а справочник API в консоли и интеграторы читают его отсюда.
"""

from functools import cache

from fastapi import APIRouter
from fastapi.responses import Response

from alert_hub.config import contracts_dir

router = APIRouter(prefix="/api/v1", tags=["contract"])


@cache
def _contract() -> bytes:
    return (contracts_dir() / "openapi.yaml").read_bytes()


@router.get("/openapi.yaml", operation_id="getOpenApiContract")
async def get_openapi_contract() -> Response:
    """Текст контракта; нет файла — 404."""
    try:
        body = _contract()
    except OSError:
        return Response(status_code=404)
    return Response(content=body, media_type="application/yaml")
