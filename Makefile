# Команды разработки. Главные: make up (поднять всё) и make check (все проверки перед коммитом, AGENTS 8.4).
COMPOSE ?= docker compose
POSTGRES_PASSWORD ?= postgres-local
POSTGRES_HOST_PORT ?= 25432
TEST_ADMIN_URL ?= postgresql://postgres:$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_HOST_PORT)/postgres

.PHONY: up down logs check check-backend check-frontend test-db e2e load

up: ## Поднять Alert Hub со всеми зависимостями и заглушками (NFR-12)
	$(COMPOSE) up -d --build --wait

down: ## Остановить (данные БД сохраняются в volume)
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f alert-hub-api alert-hub-workers

test-db: ## PostgreSQL, RabbitMQ и Redis для интеграционных тестов
	$(COMPOSE) up -d --wait postgres rabbitmq redis

check: check-backend check-frontend

check-backend: test-db
	cd backend && uv run ruff check src alembic ../tests ../mocks ../scripts
	cd backend && uv run ruff format --check src alembic ../tests ../mocks ../scripts
	cd backend && uv run mypy
	cd backend && uv run lint-imports
	python3 scripts/check_code_size.py
	cd backend && ALERTHUB_TEST_ADMIN_URL="$(TEST_ADMIN_URL)" uv run coverage run -m pytest -c pyproject.toml
	cd backend && uv run coverage report --skip-empty
	# NFR-10: ядро правил и алертов покрыто не меньше чем на 80 %, иначе проверка падает.
	cd backend && uv run coverage report --skip-empty --fail-under=80 --include='src/alert_hub/domain/rules/*,src/alert_hub/domain/alerts/*'

check-frontend:
	cd frontend && npm ci && npm run check

load: test-db ## Нагрузка NFR-3 (AGENTS 4, п. 30): 5 000 трекеров, 500 сообщений в секунду; долго, в make check не входит
	cd backend && ALERTHUB_TEST_LOAD=1 ALERTHUB_TEST_PARAMETERS_CACHE_TTL_SEC=30 ALERTHUB_TEST_ADMIN_URL="$(TEST_ADMIN_URL)" uv run pytest -c pyproject.toml ../tests/load -s

e2e: ## Сквозной сценарий консоли (нужен make up)
	cd frontend && npx playwright test
