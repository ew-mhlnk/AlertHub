# Образ Alert Hub (API, воркеры, миграции). Multi-stage: в итоговом образе нет dev-пакетов и uv (AGENTS 9.6).
FROM python:3.12-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.11.32
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home --uid 10001 alerthub
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY alembic.ini ./
COPY alembic ./alembic
# Схемы контрактов из корня репозитория (дополнительный контекст сборки contracts в docker-compose.yml).
COPY --from=contracts . ./contracts
ENV ALERTHUB_CONTRACTS_DIR=/app/contracts
USER alerthub
EXPOSE 8000
CMD ["uvicorn", "alert_hub.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-graceful-shutdown", "20"]
