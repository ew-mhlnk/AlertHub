# Oracle / TmsBridge не отвечает

**Признаки:** технический алерт `TECH-DOCS`; `POST /api/v1/checks/trip` отвечает `503 documents_unavailable`; в TMS не проходят проверки перед рейсом; события рейсов (`tms.events`) не приходят.

Alert Hub не ходит в Oracle сам: документы он читает через read-only эндпоинт TmsBridge (таймаут 3 с), а события рейсов получает от TmsBridge через RabbitMQ.

## Первые 5 минут

1. Предупредите диспетчеров: проверка документов перед рейсом (FR-20) сейчас не работает. Решение, выпускать ли рейс без проверки, принимает TMS: Alert Hub отвечает `503`, а не «документы в порядке».
2. Проверьте TmsBridge напрямую: `curl -s "$ALERTHUB_TMS_BRIDGE_URL/documents?driver=...&tractor=...&trailer=..."`.
   Состояние копии: `GET /health/ready` — `role` (`leader` публикует, `standby` ждёт) и `sync_age_sec`, сколько секунд назад была последняя сверка с Oracle.
3. Если TmsBridge жив, а Oracle нет — эскалируйте администраторам Oracle (схема `PERSONA`).
4. Очередь `alerthub.tms.events`: сообщения копятся — TmsBridge публикует, Alert Hub не разбирает (см. [alerthub-down.md](alerthub-down.md)); очередь пустая и новых рейсов нет — TmsBridge не публикует.

## Что происходит, пока TmsBridge недоступен

* Ежесуточная проверка документов (`documents_daily_check`) и проверки после событий рейса повторяются по расписанию `scheduled_jobs`: после восстановления они пройдут сами.
* Рейсы, о которых Alert Hub не узнал, не попадут в правила FR-1…FR-4 по температуре и геозонам, пока событие рейса не придёт.

## Ошибка `mass_cancellation_blocked` в логах TmsBridge

За один проход пропало больше половины открытых рейсов. Обычно это сбой view или прав в Oracle, поэтому контроль с рейсов не снят. Проверьте `SELECT COUNT(*) FROM PERSONA.V_ALERT_TRIP WHERE WAYBILL_STATUS = 2`. Если рейсы действительно удалили, снимайте контроль частями: в PostgreSQL `UPDATE tms_bridge.published_trips SET state = 'cancelled' WHERE trip_id IN (...)` и закройте алерты этих рейсов в консоли.

## Ошибка `mass_disappearance_blocked` в логах TmsBridge

За один проход из Oracle пропало больше половины сотрудников или ждущих заказов (`record_event` говорит, кого). Обычно это тоже сбой view или прав, поэтому никто не выключен и просьбы по заказам не закрыты. Проверьте `SELECT COUNT(*) FROM PERSONA.V_ALERT_EMPLOYEE` и `SELECT COUNT(*) FROM PERSONA.V_ALERT_ORDER`. Когда строки вернутся, ошибка уйдёт сама.

## Alert Hub восстановили из копии: переслать всё заново

`UPDATE tms_bridge.published_trips SET content_hash = '' WHERE state = 'open'` — в течение минуты TmsBridge отправит снимки заново. То же для заказов и сотрудников: `UPDATE tms_bridge.published_orders SET content_hash = '' WHERE tracked` и `UPDATE tms_bridge.published_employees SET content_hash = '' WHERE tracked` (сотрудники — в течение 10 минут).

## После восстановления

* TmsBridge сам находит всё, что изменилось за время простоя: первая сверка после старта сравнивает все открытые рейсы.

* `TECH-DOCS` закрывается, когда проверка снова проходит.
* `alerthub_scheduled_jobs_pending{kind="documents_check"}` уменьшается до обычного уровня.
* Проверьте в TMS, что открытые за время сбоя рейсы появились в Alert Hub: `GET /api/v1/alerts?tms_trip_id=...` или карточка рейса в консоли.
