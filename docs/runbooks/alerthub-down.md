# Alert Hub не отвечает, пропал внешний пульс

**Признаки:** `AlertHubApiDown`, `AlertHubHeartbeatStale`, тревога внешнего мониторинга «нет пульса», `AlertHubMetricsSourceDown`, `AlertHubQueueNoConsumers`.

Внешний пульс воркер шлёт раз в минуту (`ALERTHUB_HEARTBEAT_URL`), и только когда доступны PostgreSQL, RabbitMQ и Redis. Пропал пульс — значит, ни одна реплика воркера не работает или у неё нет зависимостей. Пока Alert Hub лежит, **алерты не создаются и не эскалируются**: предупредите диспетчеров, что контроль рейсов временно вручную.

## Первые 5 минут

1. Предупредите диспетчерскую смену.
2. `curl -s http://<api>/health/live` — жив ли процесс API.
3. `curl -s http://<api>/health/ready` — какая зависимость недоступна.
4. Посмотрите, запущены ли контейнеры или поды API и воркеров и нет ли циклических перезапусков: `docker compose ps`, `docker compose logs --tail 200 alert-hub-workers`.

## Причины и действия

| Что видно | Что делать |
| --- | --- |
| `database` недоступна | Восстановите PostgreSQL или переключитесь на реплику (AGENTS 4, п. 27). Воркеры сами ждут БД и не отправляют сообщения в DLQ; после возврата БД продолжат с места остановки. |
| `broker` недоступен | Восстановите RabbitMQ (кластер из 3 узлов, quorum queues). Сообщения PFT накопятся у издателя или в очередях; после возврата приём догонит. |
| `cache` недоступен | См. [redis-lost.md](redis-lost.md). Без Redis пульс не уходит намеренно. |
| `/health/ready` в порядке, но нет потребителей очереди (`AlertHubQueueNoConsumers`) | Воркеры не запущены или упали при старте: смотрите логи воркеров, проверьте переменные окружения (`ConfigurationError` в логе называет недостающую). |
| `alerthub_metrics_source_up{source="rabbitmq"} 0`, а `broker` в `/health/ready` доступен | Не объявлена топология: запустите `python -m alert_hub.workers.declare_topology` (сервис `broker-setup`). |

## После восстановления

* Пульс снова приходит, `AlertHubHeartbeatStale` закрылось.
* Очереди разбираются: `alerthub_queue_messages` падает. Если накопилось много — [late-alerts-after-outage.md](late-alerts-after-outage.md).
* После холодного старта алерты о молчании трекеров (FR-8, FR-9) не открываются `liveness_grace_sec` (10 минут), пока LastSeen не догонит очередь, — это ожидаемо.
