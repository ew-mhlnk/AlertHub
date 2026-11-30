"""Эндпоинты /health/live, /health/ready и /health (ТЗ 7.1; D-6). Без авторизации."""

from fastapi import APIRouter, Request, Response, status

from alert_hub.api.schemas.health import HealthChecks, HealthLiveResponse, HealthReadyResponse
from alert_hub.application.use_cases.check_readiness import CheckReadiness, ReadinessReport

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthLiveResponse, operation_id="getHealthLive")
async def health_live() -> HealthLiveResponse:
    """Процесс отвечает. Зависимости не проверяются, чтобы оркестратор не перезапускал сервис из-за БД."""
    return HealthLiveResponse()


@router.get(
    "/health/ready",
    response_model=HealthReadyResponse,
    operation_id="getHealthReady",
    response_model_exclude_none=True,
    responses={503: {"model": HealthReadyResponse}},
)
async def health_ready(request: Request, response: Response) -> HealthReadyResponse:
    """Реальная проверка PostgreSQL, RabbitMQ и Redis. 503, если хоть одна недоступна; pft_heartbeat — справочно."""
    return await _readiness(request, response)


@router.get(
    "/health",
    response_model=HealthReadyResponse,
    operation_id="getHealth",
    response_model_exclude_none=True,
    responses={503: {"model": HealthReadyResponse}},
)
async def health(request: Request, response: Response) -> HealthReadyResponse:
    """GET /health из ТЗ 7.1 — тот же ответ, что /health/ready."""
    return await _readiness(request, response)


async def _readiness(request: Request, response: Response) -> HealthReadyResponse:
    check_readiness: CheckReadiness = request.app.state.check_readiness
    report = await check_readiness.execute()
    if not report.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return _to_response(report)


def _to_response(report: ReadinessReport) -> HealthReadyResponse:
    statuses = {component.name: "ok" if component.healthy else "fail" for component in report.components}
    checks = HealthChecks.model_validate(statuses)
    return HealthReadyResponse(status="ok" if report.ready else "fail", checks=checks)
