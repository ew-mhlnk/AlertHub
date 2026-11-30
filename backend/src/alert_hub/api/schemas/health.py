"""HTTP-схемы ответов health (contracts/openapi.yaml: HealthLive, HealthReady)."""

from typing import Literal

from pydantic import BaseModel

HealthCheckStatus = Literal["ok", "fail"]


class HealthLiveResponse(BaseModel):
    """Процесс жив."""

    status: Literal["ok"] = "ok"


class HealthChecks(BaseModel):
    """Состояние каждой зависимости без внутренних деталей."""

    database: HealthCheckStatus
    broker: HealthCheckStatus
    cache: HealthCheckStatus


class HealthReadyResponse(BaseModel):
    """Готовность сервиса: ok, только если все зависимости ok."""

    status: HealthCheckStatus
    checks: HealthChecks
