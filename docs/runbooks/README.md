# Инструкции дежурным Alert Hub

Как пользоваться: правило оповещения Prometheus (`infra/prometheus/alert-rules.yml`) указывает в поле `runbook`, какую инструкцию открыть. Каждая инструкция построена одинаково: признаки, первые 5 минут, причины, как убедиться, что всё восстановилось.

| Ситуация | Инструкция | Правила оповещения |
| --- | --- | --- |
| Alert Hub не отвечает, пропал внешний пульс | [alerthub-down.md](alerthub-down.md) | `AlertHubApiDown`, `AlertHubHeartbeatStale`, `AlertHubMetricsSourceDown`, `AlertHubQueueNoConsumers` |
| PFT не отвечает, нет показаний, пропуски `seq` | [pft-unavailable.md](pft-unavailable.md) | `AlertHubPftHeartbeatLost`, `AlertHubNoReadings`, `AlertHubSeqGapsHigh`, `AlertHubReconcileDiscrepancies`, `AlertHubGapRecoveryFailed` |
| Oracle / TmsBridge не отвечает | [tms-bridge-unavailable.md](tms-bridge-unavailable.md) | технический алерт `TECH-DOCS` |
| Растёт DLQ | [dlq-growing.md](dlq-growing.md) | `AlertHubDlqNotEmpty`, `AlertHubDlqGrowing` |
| Массовые late-алерты после простоя, шторм алертов, очередь копится | [late-alerts-after-outage.md](late-alerts-after-outage.md) | `AlertHubAlertStorm`, `AlertHubQueueBacklog`, `AlertHubProcessingSlow` |
| Отстают таймеры эскалации и другие задачи | [jobs-lag.md](jobs-lag.md) | `AlertHubScheduledJobsLag`, `AlertHubScheduledJobsFailed` |
| Не доходят уведомления | [delivery-failures.md](delivery-failures.md) | `AlertHubDeliveryFailures`, `AlertHubDeliveryTemporaryFailures`, `AlertHubSlowReactions`, `TECH-DELIVERY` |
| Потерян Redis | [redis-lost.md](redis-lost.md) | `AlertHubMetricsSourceDown{source="redis"}` |
| Восстановление из бэкапа | [backup-restore.md](backup-restore.md) | — |
| Ротация ключей и секретов | [key-rotation.md](key-rotation.md) | — |

## Технические алерты `TECH-*`

Их Alert Hub открывает сам и шлёт ролям `admin` и `tech` (`AlertHubTechAlertsOpen`):

| Код | Что значит | Куда смотреть |
| --- | --- | --- |
| `TECH-DLQ` | сообщение не прошло проверку контракта | [dlq-growing.md](dlq-growing.md) |
| `TECH-GAP` | дозапрос пропусков у PFT не удался | [pft-unavailable.md](pft-unavailable.md) |
| `TECH-DOCS` | TmsBridge недоступен для проверки документов | [tms-bridge-unavailable.md](tms-bridge-unavailable.md) |
| `TECH-DELIVERY` | у сотрудника не сработал ни основной, ни резервный канал | [delivery-failures.md](delivery-failures.md) |
| `TECH-EMPLOYEE` | у сотрудника в TMS нет табельного номера, или номер уже занят другим `TSOTR.ID` | исправить данные в TMS; если верный — новый ID, отвязать прежний в карточке сотрудника в консоли, следующий снимок рейса привяжет верный |
| `TECH-TRIP-UNIT` | у прицепа рейса нет трекера | проверить рейс и сопоставление прицепа (справочник `unit_mappings`) |
| `TECH-TRIP-TEMP`, `TECH-TRIP-DATES`, `TECH-TRIP-POINT` | в заказе не заполнены режим или диапазон, даты, координаты точки | менеджер рейса заполняет поле в TMS, алерт закроется сам; с какой даты заказа проверять — параметр `order_hygiene_from` |

## Общие команды

* Готовность: `curl -s http://<api>/health/ready` — какая зависимость недоступна (`database`, `broker`, `cache`, `pft_heartbeat`).
* Метрики: `curl -s -H "Authorization: Bearer $ALERTHUB_METRICS_TOKEN" http://<api>/metrics`.
* Логи: `docker compose logs -f alert-hub-api alert-hub-workers` (локально) или сборщик логов по `trace_id` из ответа API.
* Разбор DLQ, ручное закрытие, режим обслуживания, повтор уведомления — через консоль или админ-API; каждое действие пишется в `AuditLog`.
