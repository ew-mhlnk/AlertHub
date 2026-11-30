# Тесты Alert Hub

| Папка | Что проверяет | Нужна БД |
| --- | --- | --- |
| `unit/` | Логика без внешних систем (NFR-10) | нет |
| `contract/` | Схемы `contracts/` и сообщения заглушек по ним (AGENTS 4, п. 30) | нет |
| `integration/` | Миграции, роли и запреты на журналах; приём PFT на настоящих RabbitMQ, Redis и PostgreSQL с заглушкой PFT, включая приёмку этапа 1 (NFR-11) | да |
| `resilience/`, `load/` | Появятся на этапах 4 и 7 | — |

Запуск всех проверок — `make check` из корня репозитория. Интеграционным тестам нужны PostgreSQL, RabbitMQ и Redis
из Docker Compose (`make test-db` поднимает все три); адрес PostgreSQL — `ALERTHUB_TEST_ADMIN_URL`, брокера и Redis —
`ALERTHUB_TEST_RABBITMQ_URL` и `ALERTHUB_TEST_REDIS_URL` (по умолчанию порты 55672 и 56379 с хоста).
Тесты берут отдельный vhost RabbitMQ `alerthub_test` и базу Redis 15, поэтому не мешают запущенному `make up`.
