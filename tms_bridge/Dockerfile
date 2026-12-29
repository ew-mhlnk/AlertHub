# Образ TmsBridge. Multi-stage: в итоговом образе нет dev-пакетов и uv (AGENTS 9.6). Клиент Oracle не нужен.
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
RUN useradd --create-home --uid 10001 tmsbridge
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
USER tmsbridge
EXPOSE 8082
CMD ["uvicorn", "tms_bridge.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8082", "--timeout-graceful-shutdown", "20"]
