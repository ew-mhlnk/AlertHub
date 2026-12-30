# TmsBridge

Читает рейсы, сотрудников и документы из Oracle TMS и передаёт их в Alert Hub. В Oracle ничего не пишет.

## Как работает

1. Каждые 4 секунды смотрит, какие рейсы появились в аудите (`V_ALERT_CHANGE`).
2. Ждёт 6 секунд тишины по рейсу: одно сохранение в FoxPro состоит из нескольких записей.
3. Читает рейс целиком (`V_ALERT_TRIP`), сравнивает с прошлой отправкой и отправляет разницу в `tms.events`.
4. Раз в минуту перечитывает все открытые рейсы. Так находятся правки заказов, точек и статусов водителя, у которых аудита нет, и всё, что случилось за время простоя.
5. В той же сверке смотрит заказы, которые ещё не в рейсе (`V_ALERT_ORDER`), и раз в 10 минут — всех сотрудников (`V_ALERT_EMPLOYEE`). Отправляет только изменения: `order.updated` и `employee.updated`.
6. Отвечает Alert Hub на `GET /documents` и `GET /document-types` (`V_ALERT_DOCUMENT`).

Запускать можно две копии: публикует одна, вторая ждёт. Память о последней отправке лежит в PostgreSQL, схема `tms_bridge`; там только номера рейсов, заказов, сотрудников и отпечатки, личных данных нет.

## Установка на Oracle

Сначала тестовая база, потом рабочая.

| Шаг | Файл | Под кем |
| --- | --- | --- |
| 1 | `sql/01_views.sql` — пять view, только чтение | `PERSONA` |
| 2 | `sql/02_user.sql` — пользователь `ALERTHUB_RO`, видит только эти view. Пароль задаётся отдельной командой, она в конце файла | администратор базы |
| 3 | `sql/03_check.sql` — проверка, только количества | `ALERTHUB_RO` или `PERSONA` |
| Откат | `sql/99_rollback.sql` — удаляет view и пользователя | администратор базы |

Таблицы, данные и триггеры TMS скрипты не трогают.

## Запуск

Порядок выкладки: сначала `broker-setup` и Alert Hub, потом TmsBridge. Если очереди для нового события ещё нет, брокер вернёт сообщение, и TmsBridge остановит отправку до следующей попытки.

```bash
# .env: TMS_BRIDGE_ORACLE_DSN=host:1521/service, TMS_BRIDGE_ORACLE_PASSWORD=..., ALERTHUB_TMS_BRIDGE_URL=http://tms-bridge:8082
docker compose --profile oracle up -d --build --wait
docker compose stop tms-mock   # заглушка больше не нужна
```

Имя сервиса для `TMS_BRIDGE_ORACLE_DSN` показывает под `SYSTEM` запрос `SELECT VALUE FROM V$PARAMETER WHERE NAME = 'service_names'`. Пароль в `.env` берите в одинарные кавычки: без них Compose подставит переменную вместо `$`. Если Oracle стоит на том же компьютере, что и Docker, вместо `localhost` пишите `host.docker.internal`.

В базе PostgreSQL, созданной раньше, роли `tms_bridge` ещё нет. Один раз (локальный пароль из `.env.example`; на сервере — свой, он же в `TMS_BRIDGE_DB_PASSWORD`):

```bash
docker compose exec postgres psql -U postgres -d alerthub -c "CREATE ROLE tms_bridge LOGIN PASSWORD 'tms-bridge-local'" -c "GRANT CONNECT ON DATABASE alerthub TO tms_bridge" -c "CREATE SCHEMA tms_bridge AUTHORIZATION tms_bridge"
```

| Переменная | По умолчанию | Что значит |
| --- | --- | --- |
| `TMS_BRIDGE_TMS_ZONE` | `Europe/Minsk` | в каком поясе TMS хранит даты |
| `TMS_BRIDGE_TRIP_MAX_AGE_DAYS` | `60` | рейсы, начатые раньше, и заказы, созданные раньше, под контроль не берутся |
| `TMS_BRIDGE_POLL_SEC` | `4` | как часто смотреть аудит |
| `TMS_BRIDGE_AUDIT_WINDOW_SEC` | `120` | за какой срок смотреть аудит |
| `TMS_BRIDGE_QUIET_SEC`, `TMS_BRIDGE_MAX_WAIT_SEC` | `6`, `30` | сколько ждать тишины по рейсу и сколько самое большее |
| `TMS_BRIDGE_FULL_SYNC_SEC` | `60` | как часто перечитывать все открытые рейсы и ждущие заказы |
| `TMS_BRIDGE_EMPLOYEE_SYNC_SEC` | `600` | как часто перечитывать всех сотрудников |

## Проверка

`make check-tms-bridge` поднимает пустую Oracle в контейнере, ставит на неё эти же SQL-скрипты и проверяет путь от правки в таблице до сообщения в очереди. Сбои в работе — [runbook](../docs/runbooks/tms-bridge-unavailable.md).
