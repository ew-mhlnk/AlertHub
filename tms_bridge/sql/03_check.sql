-- Проверка после установки. Только SELECT, без ФИО и телефонов. Запускать под ALERTHUB_RO или PERSONA.
-- Прислать результаты с номерами и временем выполнения (Elapsed); если запрос упал - текст ошибки.
-- Запрос 41 TmsBridge повторяет раз в минуту: если он идёт дольше 5 секунд, нужен индекс.
SET TIMING ON

-- 41. Открытые рейсы за 60 дней: сколько, есть ли прицеп, водитель, менеджер
SELECT 41 AS q, COUNT(DISTINCT TRIP_ID) AS trips, COUNT(ORDER_ID) AS orders_cnt, COUNT(DISTINCT TRAILER_ID) AS trailers,
       COUNT(DISTINCT CASE WHEN DRIVER1_ID IS NULL THEN TRIP_ID END) AS trips_without_driver,
       SUM(CASE WHEN ORDER_ID IS NOT NULL AND MANAGER_ID IS NULL THEN 1 ELSE 0 END) AS orders_without_manager
FROM PERSONA.V_ALERT_TRIP WHERE WAYBILL_STATUS = 2 AND DATE_START >= SYSDATE - 60;

-- 42. Чего не хватает в заказах открытых рейсов: столько просьб получат менеджеры в первый день
SELECT 42 AS q, COUNT(*) AS orders_cnt,
       SUM(CASE WHEN NVL(REEFER_MODE, 0) = 0 THEN 1 ELSE 0 END) AS no_mode,
       SUM(CASE WHEN REEFER_MODE IN (2, 3) AND NVL(TEMP_MIN_1, 0) = 0 AND NVL(TEMP_MAX_1, 0) = 0 THEN 1 ELSE 0 END) AS no_range,
       SUM(CASE WHEN PLANNED_LOADING IS NULL OR PLANNED_UNLOADING IS NULL THEN 1 ELSE 0 END) AS no_dates,
       SUM(CASE WHEN NVL(LOADING_LAT, 0) = 0 OR NVL(LOADING_RADIUS, 0) = 0
                  OR NVL(UNLOADING_LAT, 0) = 0 OR NVL(UNLOADING_RADIUS, 0) = 0 THEN 1 ELSE 0 END) AS no_points,
       COUNT(UNLOADED) AS departed_marks
FROM PERSONA.V_ALERT_TRIP WHERE WAYBILL_STATUS = 2 AND DATE_START >= SYSDATE - 60 AND ORDER_ID IS NOT NULL;

-- 43. Изменения за последние сутки (если ноль на рабочей базе - аудит не пишется)
SELECT 43 AS q, SOURCE, COUNT(*) AS cnt FROM PERSONA.V_ALERT_CHANGE
WHERE CHANGED_AT >= CAST(SYSTIMESTAMP AS TIMESTAMP) - INTERVAL '1' DAY GROUP BY SOURCE;

-- 44. Документы и сотрудники
SELECT 44 AS q, SUBJECT_KIND, COUNT(*) AS cnt, COUNT(WARN_DAYS) AS has_warn_days FROM PERSONA.V_ALERT_DOCUMENT GROUP BY SUBJECT_KIND;
SELECT 45 AS q, COUNT(*) AS employees, COUNT(TABN) AS has_tabn, COUNT(PHONE) AS has_phone FROM PERSONA.V_ALERT_EMPLOYEE;
