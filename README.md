# Alert Hub

Сервис-посредник, который получает данные из системы перевозок (TMS) и системы мониторинга транспорта (PFT), проверяет их по правилам, создаёт алерты, уведомляет ответственных сотрудников и контролирует их реакцию и эскалацию.

Полное техническое задание: [docs/spec.md](docs/spec.md).

## Статус

Сданы этапы 0–7: приём данных PFT и событий TMS, правила и алерты, уведомления и реакции, эскалация, контроль
молчания, документы рейса, публичный API и webhooks, метрики и консоль администрирования. Тесты отказов и нагрузки —
в `tests/resilience/` и `tests/load/` (см. [tests/README.md](tests/README.md)). Стек и правила разработки —
в [AGENTS.md](AGENTS.md). Соответствие терминов ТЗ и имён в коде — в [docs/GLOSSARY_MAP.md](docs/GLOSSARY_MAP.md),
инструкции дежурным — в [docs/runbooks/](docs/runbooks/).

ТЗ в `docs/spec.md` не правится. Наши сознательные отличия от ТЗ (например, веб-консоль на React) перечислены в [AGENTS.md, раздел 10](AGENTS.md#10-сознательные-отличия-от-тз-наши-правила), открытые вопросы и бэклог — в разделе 11.

## Из чего состоит

- `backend/` — сам Alert Hub (Python): API, воркеры, миграции БД.
- `frontend/` — веб-консоль на React: страница реакции по ссылке из письма, просмотр алертов, справочники и права.
- `contracts/` — схемы сообщений и API, общие для всех: `pft-telemetry`, `tms-events`, `tms-documents`, `tms-document-types`, `events`, `webhook-events`, `openapi.yaml`.
- `mocks/` — заглушки PFT, TmsBridge, каналов и SSO для локального запуска и тестов.
- `tests/` — модульные, контрактные и интеграционные тесты.
- `infra/` — служебные файлы окружения (создание ролей PostgreSQL), `scripts/` — проверки кода.
- `tms_bridge/` — отдельный сервис, который читает данные TMS из Oracle (появится позже).

## Как запустить у себя

Нужен только [Docker Desktop](https://www.docker.com/products/docker-desktop/) (или Docker Engine с Compose v2).

```bash
git clone https://github.com/ew-mhlnk/alerthub.git
cd alerthub
docker compose up -d --build --wait
```

**Windows.** В репозитории есть `.gitattributes`, поэтому git выгружает файлы с LF-переводами строк, как нужно
Linux-контейнерам. Если вы клонировали репозиторий раньше и PostgreSQL падает с `/bin/sh^M: bad interpreter`,
обновите файлы и пересоздайте базу (её инициализация уже прошла с ошибкой). `git reset --hard` сотрёт
незакоммиченные правки, сохраните их заранее:

```powershell
git pull
git rm --cached -r -q .
git reset --hard
docker compose down -v
docker compose up -d --build --wait
```

Первый запуск собирает образы, это занимает несколько минут. Когда команда завершится, откройте:

| Что | Адрес |
| --- | --- |
| Состояние сервиса (`GET /health`) | http://localhost:8000/health — ответ `{"status":"ok", ...}` |
| Консоль (вход через SSO-заглушку, выберите любого тестового пользователя) | http://localhost:8080 |
| Очереди RabbitMQ (логин `alerthub`, пароль `alerthub-rabbit-local`) | http://localhost:15672 |
| Заглушка PFT: трекеры и их последний `seq` | http://localhost:8081/units/state |
| Заглушка TmsBridge: документы | http://localhost:8082/documents?driver=1&tractor=2&trailer=3 |
| PostgreSQL (для DBeaver и т. п., пользователь `alerthub_owner`, пароль `alerthub-owner-local`) | `localhost:25432`, база `alerthub` |
| Что «отправили» каналы: почта, Telegram, Viber, TruckOffice | http://localhost:8083/mail/messages (и `telegram`, `viber`, `truckoffice`) |
| Метрики Prometheus (только с `docker compose --profile monitoring up -d`) | http://localhost:9090/alerts |

Проверить приём данных вручную (сценарий приёмки этапа 1: 1000 сообщений, 20 пропусков, 10 дублей):

```bash
curl -X POST http://localhost:8081/scenarios/acceptance -H 'content-type: application/json' -d '{}'
```

Ответ покажет `unit_id` нового трекера. Через несколько секунд в таблице `unit_sequences` у него будет `last_seq = 999`,
а после ближайшей сверки (до 5 минут) — `1000`: последнее сообщение заглушка пропускает специально, его находит только сверка.

В консоли тестовые пользователи SSO-заглушки: `viewer`, `operator`, `admin`, `auditor` (пароля нет, выбирается
по ссылке). Под `admin` видны разделы администрирования: справочники (правка с проверкой версии), DLQ, клиенты API
и подписки webhooks; под `operator` — алерты и реакции.

Остановить: `docker compose down`. Остановить и стереть данные БД: `docker compose down -v`.
Пароли выше — только для локального запуска; поменять их можно в файле `.env` (образец — `.env.example`).

## Проверки перед коммитом

`make check` запускает всё сразу (AGENTS 8.4): ruff, mypy, проверку границ слоёв, лимиты размера файлов и функций,
все тесты бэкенда на PostgreSQL из Docker Compose и проверки консоли (eslint, tsc, vitest, совпадение клиента API с `openapi.yaml`).
Для бэкенда нужен [uv](https://docs.astral.sh/uv/) (`cd backend && uv sync`), для консоли — Node.js 22.
Сквозной сценарий консоли: `make up`, затем `make e2e`. Те же проверки идут в GitHub Actions на каждый PR.

## Этапы работ

Работа ведётся строго по этапам; каждый этап сдаётся по критериям приёмки (ТЗ, раздел 9).

| Этап | Содержание |
| --- | --- |
| 0 | Каркас и контракты: структура модулей, JSON Schema PFT, OpenAPI, Docker Compose, миграции |
| 1 | Приём данных PFT: consumer, дедупликация, контроль seq, дозапрос пропусков, сверка |
| 2 | Правила и алерты: привязка к рейсу, правила FR-1…FR-4, статусная машина, авто-закрытие |
| 3 | Уведомления и реакции: получатели, каналы, шаблоны, реакции, политика закрытия, страница реакции по ссылке |
| 4 | Эскалация: планировщик по каждому получателю, таймеры вне памяти процесса |
| 5 | Контроль молчания: heartbeat PFT, молчание трекеров и датчиков, режим обслуживания |
| 6 | Документы рейса: адаптер хранилища, `POST /checks/trip`, правила FR-5, FR-6 |
| 7 | Публичный API и webhooks: все эндпоинты, HMAC, права, аудит, метрики, консоль администрирования |

Зависимости: 0 → 1 → 2 → 3 → 4; 2 → 5; 3 → 6; этапы 4, 5, 6 → 7.
