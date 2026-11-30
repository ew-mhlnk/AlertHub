# Один образ для всех заглушек; какой сервис запускать, задаёт command в docker-compose.yml.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./mocks
RUN useradd --create-home --uid 10001 mock
USER mock
ENV PYTHONPATH=/app/mocks
