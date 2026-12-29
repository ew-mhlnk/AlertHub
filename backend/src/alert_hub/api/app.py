"""Сборка FastAPI-приложения. Зависимости передаются снаружи — так приложение легко тестировать."""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI

from alert_hub.api.errors import install_error_handlers
from alert_hub.api.middleware.idempotency import idempotency_middleware
from alert_hub.api.middleware.trace_id import trace_id_middleware
from alert_hub.api.services import ApiServices
from alert_hub.api.v1.routers import (
    alerts,
    api_clients,
    channels,
    checks,
    console_access,
    contract,
    directories,
    dlq,
    document_types,
    employees,
    employees_admin,
    events,
    health,
    integrations_telegram,
    integrations_viber,
    metrics,
    reaction_links,
    reactions,
    units,
    webhook_tools,
    webhooks,
)
from alert_hub.application.ports.health import HealthProbe
from alert_hub.application.use_cases.check_readiness import CheckReadiness

ShutdownHook = Callable[[], Awaitable[None]]


def create_app(
    probes: Sequence[HealthProbe],
    health_timeout_sec: float,
    on_shutdown: Sequence[ShutdownHook] = (),
    services: ApiServices | None = None,
) -> FastAPI:
    """Создаёт приложение. on_shutdown закрывает соединения с БД и Redis при остановке (AGENTS 9.3).

    services — сценарии /api/v1; без них поднимаются только /health (так тестируется каркас).
    """
    app = FastAPI(
        title="Alert Hub API",
        version="1.0.0",
        lifespan=_lifespan(tuple(on_shutdown)),
        # Публичный контракт — contracts/openapi.yaml; встроенная схема FastAPI его не заменяет.
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.state.check_readiness = CheckReadiness(probes=probes, timeout_sec=health_timeout_sec)
    app.middleware("http")(idempotency_middleware)
    app.middleware("http")(trace_id_middleware)
    app.include_router(health.router)
    app.include_router(contract.router)
    install_error_handlers(app)
    if services is not None:
        _include_v1(app, services)
    return app


def _include_v1(app: FastAPI, services: ApiServices) -> None:
    app.state.services = services
    routers = (reactions, alerts, reaction_links, integrations_telegram, integrations_viber, units, employees, events)
    for module in routers:
        app.include_router(module.router)
    if services.check_trip is not None:
        app.include_router(checks.router)
    if services.metrics is not None:
        app.state.metrics = services.metrics
        app.include_router(metrics.router)
    _include_admin(app, services)


def _include_admin(app: FastAPI, services: ApiServices) -> None:
    webhooks_on = services.admin is not None and services.admin.webhooks is not None
    if services.admin is not None:
        app.include_router(api_clients.router)
        app.include_router(dlq.router)
        if services.admin.directories is not None:
            app.include_router(directories.router)
    if webhooks_on:
        app.include_router(webhooks.router)
    if services.console is not None:
        for module in (console_access, employees_admin, channels):
            app.include_router(module.router)
        if webhooks_on:
            app.include_router(webhook_tools.router)
        if services.console.document_types is not None:
            app.include_router(document_types.router)


def _lifespan(
    on_shutdown: tuple[ShutdownHook, ...],
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        for hook in on_shutdown:
            await hook()

    return lifespan
