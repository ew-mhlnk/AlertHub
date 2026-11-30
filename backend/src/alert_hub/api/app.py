"""Сборка FastAPI-приложения. Зависимости передаются снаружи — так приложение легко тестировать."""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI

from alert_hub.api.middleware.trace_id import trace_id_middleware
from alert_hub.api.v1.routers import health
from alert_hub.application.ports.health import HealthProbe
from alert_hub.application.use_cases.check_readiness import CheckReadiness

ShutdownHook = Callable[[], Awaitable[None]]


def create_app(
    probes: Sequence[HealthProbe], health_timeout_sec: float, on_shutdown: Sequence[ShutdownHook] = ()
) -> FastAPI:
    """Создаёт приложение. on_shutdown закрывает соединения с БД и Redis при остановке (AGENTS 9.3)."""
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
    app.middleware("http")(trace_id_middleware)
    app.include_router(health.router)
    return app


def _lifespan(
    on_shutdown: tuple[ShutdownHook, ...],
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        for hook in on_shutdown:
            await hook()

    return lifespan
