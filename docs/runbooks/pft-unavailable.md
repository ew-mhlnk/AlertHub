# PFT не отвечает, нет показаний, пропуски seq

**Признаки:** алерт `FR-7` (потеряна связь с PFT), `AlertHubPftHeartbeatLost`, `AlertHubNoReadings`, `AlertHubSeqGapsHigh`, `AlertHubReconcileDiscrepancies`, `AlertHubGapRecoveryFailed`, технические алерты `TECH-GAP`.

Пока связи с PFT нет, Alert Hub открывает **один** алерт FR-7 и не открывает алерты молчания по каждому трекеру (FR-15) — шторма не будет. Пропущенные сообщения потом дозапрашиваются через REST PFT (история PFT — 7 дней, `pft_history_limit_sec`).

## Первые 5 минут

1. `curl -s http://<api>/health/ready` — значение `pft_heartbeat`.
2. Метрики `alerthub_pft_heartbeat_age_seconds` и `alerthub_last_reading_age_seconds`: нет heartbeat и нет показаний — PFT молчит целиком; heartbeat есть, показаний нет — проблема в публикации телеметрии.
3. Проверьте очередь `alerthub.pft.telemetry`: сообщения есть, но не разбираются — см. [alerthub-down.md](alerthub-down.md); очередь пуста — PFT не публикует.
4. Свяжитесь с поддержкой PFT, сообщите время начала и что пропало: heartbeat, телеметрия или REST.

## Пропуски seq и сверка

* `alerthub_gap_recoveries_last_day{origin="stream"}` — пропуски, найденные в потоке; `origin="reconcile"` — найденные сверкой с REST PFT раз в 5 минут. Рост `reconcile` значит, что сообщения терялись по пути, а не в PFT: проверьте RabbitMQ и сеть до него.
* `status="failed"` и `TECH-GAP` — дозапрос не удался после всех попыток. Если PFT уже доступен, а с начала сбоя прошло меньше 7 дней, дозапрос можно повторить: в консоли → DLQ или заново поставить задачу (`scheduled_jobs`, вид `gap_recovery`). Если прошло больше 7 дней, данные у PFT уже удалены: зафиксируйте период без данных в журнале смены.

## После восстановления

* FR-7 закрывается сам, когда снова приходит heartbeat.
* Показания за время сбоя приходят с флагом `late`. Как алерты по ним открываются, задаёт `late_policy` типа: см. [late-alerts-after-outage.md](late-alerts-after-outage.md).
