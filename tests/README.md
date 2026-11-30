# Тесты Alert Hub

| Папка | Что проверяет | Нужна БД |
| --- | --- | --- |
| `unit/` | Логика без внешних систем (NFR-10) | нет |
| `contract/` | Схемы `contracts/` и сообщения заглушек по ним (AGENTS 4, п. 30) | нет |
| `integration/` | Миграции, роли и запреты на журналах на настоящем PostgreSQL (NFR-11) | да |
| `resilience/`, `load/` | Появятся на этапах 4 и 7 | — |

Запуск всех проверок — `make check` из корня репозитория. Интеграционным тестам нужен PostgreSQL из Docker Compose
(`docker compose up -d postgres`); адрес задаётся переменными `ALERTHUB_TEST_OWNER_URL` и `ALERTHUB_TEST_APP_URL`.
