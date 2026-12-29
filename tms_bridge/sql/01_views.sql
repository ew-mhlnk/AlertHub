-- TmsBridge, шаг 1 из 2: view для чтения рейсов, заказов, сотрудников и документов (ТЗ 5.6-5.8, 5.10; AGENTS 10, D-10...D-18).
-- Запускать под PERSONA, сначала на ТЕСТОВОЙ базе. Oracle 19 и новее.
-- Скрипт создаёт только пять view, повторный запуск безопасен. В DBeaver: Alt+X. Таблицы, данные и триггеры он не трогает; убрать всё: 99_rollback.sql.

-- Рейс: одна строка на задание с заказом. Рейс без заказов тоже виден (поля задания пустые).
-- Даты отдаются как в TMS, местным временем; в UTC их переводит TmsBridge.
CREATE OR REPLACE VIEW V_ALERT_TRIP AS
SELECT g.KREIS                                   AS TRIP_ID,
       g.STATUS                                  AS TRIP_STATUS,
       g.DATE_N                                  AS DATE_START,
       g.DATE_K                                  AS DATE_END,
       g.KPUTLIST                                AS WAYBILL_ID,
       p.STATUS                                  AS WAYBILL_STATUS,
       NULLIF(p.KAVTO, 0)                        AS TRACTOR_ID,
       NULLIF(p.KPRIC, 0)                        AS TRAILER_ID,
       TRIM(t.GNUMP)                             AS TRAILER_PLATE,
       NULLIF(p.ID1, 0)                          AS DRIVER1_ID,
       NULLIF(p.ID2, 0)                          AS DRIVER2_ID,
       i.KIREIS                                  AS LEG_ID,
       i.KZAC                                    AS ORDER_ID,
       i.REGIMHOU                                AS REEFER_MODE,
       i.ZNACHENIEHOU                            AS SETPOINT_1,
       i.MINTEMP                                 AS TEMP_MIN_1,
       i.MAXTEMP                                 AS TEMP_MAX_1,
       i.ZNACHENIEHOU2                           AS SETPOINT_2,
       i.MINTEMP2                                AS TEMP_MIN_2,
       i.MAXTEMP2                                AS TEMP_MAX_2,
       NULLIF(i.KPZAG, 0)                        AS LOADING_POINT_ID,
       lp.LAT                                    AS LOADING_LAT,
       lp.LON                                    AS LOADING_LON,
       lp.RADIUS                                 AS LOADING_RADIUS,
       NULLIF(i.KPRAZ, 0)                        AS UNLOADING_POINT_ID,
       up.LAT                                    AS UNLOADING_LAT,
       up.LON                                    AS UNLOADING_LON,
       up.RADIUS                                 AS UNLOADING_RADIUS,
       z.DAT_LOAD_PLAN                           AS PLANNED_LOADING,
       z.DAT_UNLOAD_PLAN                         AS PLANNED_UNLOADING,
       z.DATECREATE                              AS ORDER_CREATED,
       NVL(z.IS_CANCELLED, 0)                    AS IS_CANCELLED,
       z.CANCELLED_AT                            AS CANCELLED_AT,
       -- Отметка водителя "убыл" с выгрузки. KIREIS в ней заполнен не всегда, тогда хватает заказа.
       (SELECT MAX(s.CREATED_AT)
          FROM PERSONA.TZACAZ_STATUS s
         WHERE s.KZAC = i.KZAC
           AND (s.KIREIS IS NULL OR s.KIREIS = i.KIREIS)
           AND UPPER(s.TASK_TYPE) = 'UNLOADING'
           AND UPPER(s.STATUS) = 'DEPARTED')     AS UNLOADED,
       -- Менеджер - кто создал заказ. CREATORID - его номер в ALL_USERS на момент создания; логин нужен заказам без номера.
       COALESCE(
         (SELECT MAX(NULLIF(r.IDSOTR, 0)) FROM PERSONA.RULES r WHERE r.ID = z.CREATORID),
         (SELECT MAX(NULLIF(r.IDSOTR, 0)) FROM ALL_USERS u JOIN PERSONA.RULES r ON r.ID = u.USER_ID
           WHERE u.USERNAME = UPPER(TRIM(z.USERCREATOR)))
       )                                         AS MANAGER_ID
  FROM PERSONA.TGREIS g
  JOIN PERSONA.TPUTLIST p ON p.KPUTLIST = g.KPUTLIST
  LEFT JOIN PERSONA.TPRICEP t ON t.KPRIC = p.KPRIC
  LEFT JOIN PERSONA.TIREIS i ON i.KREIS = g.KREIS AND NVL(i.KZAC, 0) <> 0
  LEFT JOIN PERSONA.TZACAZ z ON z.KZAC = i.KZAC
  LEFT JOIN PERSONA.TPOINTS lp ON lp.KP = i.KPZAG
  LEFT JOIN PERSONA.TPOINTS up ON up.KP = i.KPRAZ
WITH READ ONLY;

-- Заказы вне открытых рейсов: поля проверяются сразу после создания, не дожидаясь рейса (D-18).
-- STARTED = 1: заказ уже в выданном или закрытом рейсе, дальше он виден в V_ALERT_TRIP.
CREATE OR REPLACE VIEW V_ALERT_ORDER AS
SELECT z.KZAC                                    AS ORDER_ID,
       z.DATECREATE                              AS ORDER_CREATED,
       NVL(z.IS_CANCELLED, 0)                    AS IS_CANCELLED,
       CASE WHEN EXISTS (
         SELECT 1 FROM PERSONA.TIREIS i
           JOIN PERSONA.TGREIS g ON g.KREIS = i.KREIS
           JOIN PERSONA.TPUTLIST p ON p.KPUTLIST = g.KPUTLIST
          WHERE i.KZAC = z.KZAC AND (p.STATUS IN (2, 3, 4) OR g.DATE_K IS NOT NULL)
       ) THEN 1 ELSE 0 END                       AS STARTED,
       z.REGIMHOU                                AS REEFER_MODE,
       z.ZNACHENIEHOU                            AS SETPOINT_1,
       z.MINTEMP                                 AS TEMP_MIN_1,
       z.MAXTEMP                                 AS TEMP_MAX_1,
       z.ZNACHENIEHOU2                           AS SETPOINT_2,
       z.MINTEMP2                                AS TEMP_MIN_2,
       z.MAXTEMP2                                AS TEMP_MAX_2,
       NULLIF(z.KPZAG, 0)                        AS LOADING_POINT_ID,
       lp.LAT                                    AS LOADING_LAT,
       lp.LON                                    AS LOADING_LON,
       lp.RADIUS                                 AS LOADING_RADIUS,
       NULLIF(z.KPRAZ, 0)                        AS UNLOADING_POINT_ID,
       up.LAT                                    AS UNLOADING_LAT,
       up.LON                                    AS UNLOADING_LON,
       up.RADIUS                                 AS UNLOADING_RADIUS,
       z.DAT_LOAD_PLAN                           AS PLANNED_LOADING,
       z.DAT_UNLOAD_PLAN                         AS PLANNED_UNLOADING,
       -- Менеджер - кто создал заказ. CREATORID - его номер в ALL_USERS на момент создания; логин нужен заказам без номера.
       COALESCE(
         (SELECT MAX(NULLIF(r.IDSOTR, 0)) FROM PERSONA.RULES r WHERE r.ID = z.CREATORID),
         (SELECT MAX(NULLIF(r.IDSOTR, 0)) FROM ALL_USERS u JOIN PERSONA.RULES r ON r.ID = u.USER_ID
           WHERE u.USERNAME = UPPER(TRIM(z.USERCREATOR)))
       )                                         AS MANAGER_ID
  FROM PERSONA.TZACAZ z
  LEFT JOIN PERSONA.TPOINTS lp ON lp.KP = z.KPZAG
  LEFT JOIN PERSONA.TPOINTS up ON up.KP = z.KPRAZ
WITH READ ONLY;

-- Какие рейсы менялись: три таблицы аудита одним списком. По CHANGED_AT у них уже есть индексы.
CREATE OR REPLACE VIEW V_ALERT_CHANGE AS
SELECT 'G' AS SOURCE, a.KLOG AS LOG_ID, a.CHANGED_AT, a.KREIS AS TRIP_ID
  FROM PERSONA.TGREIS_AUDIT a
UNION ALL
SELECT 'I', a.KLOG, a.CHANGED_AT, a.KREIS
  FROM PERSONA.TIREIS_AUDIT a
UNION ALL
SELECT 'P', a.KLOG, a.CHANGED_AT, g.KREIS
  FROM PERSONA.TPUTLIST_AUDIT a
  JOIN PERSONA.TGREIS g ON g.KPUTLIST = a.KPUTLIST
WITH READ ONLY;

-- Работающие сотрудники: только то, что нужно для уведомлений. Паролей, паспортов и зарплат здесь нет.
CREATE OR REPLACE VIEW V_ALERT_EMPLOYEE AS
SELECT s.ID               AS EMPLOYEE_ID,
       NULLIF(s.TABN, 0)  AS TABN,
       TRIM(s.FIO)        AS FULL_NAME,
       TRIM(s.EMAIL)      AS EMAIL,
       NULLIF(s.MOBIL, 0) AS PHONE,
       s.KDOL             AS POSITION_CODE  -- 0 — тоже должность: «бухгалтер» в TDOLPROF
  FROM PERSONA.TSOTR s
 WHERE s.PRDEL IS NULL OR s.PRDEL > SYSDATE
WITH READ ONLY;

-- Действующие документы водителя, тягача и прицепа. PRDEL (увольнение) документом не считается.
CREATE OR REPLACE VIEW V_ALERT_DOCUMENT AS
SELECT 'driver' AS SUBJECT_KIND, d.ID AS SUBJECT_ID, NVL(TRIM(v.NVADOK), TO_CHAR(d.KVADOK)) AS DOCUMENT_TYPE,
       d.DATEND AS VALID_UNTIL, v.DAYEND AS WARN_DAYS
  FROM PERSONA.TDOKS d LEFT JOIN PERSONA.TVADOK v ON v.KVADOK = d.KVADOK
 WHERE NVL(d.ARCH, 0) = 0 AND d.DATEND IS NOT NULL
UNION ALL
SELECT 'tractor', d.KAVTO, NVL(TRIM(v.NVADOK), TO_CHAR(d.KVADOK)), d.DATEND, v.DAYEND
  FROM PERSONA.TDOKA d LEFT JOIN PERSONA.TVADOK v ON v.KVADOK = d.KVADOK
 WHERE NVL(d.ARCH, 0) = 0 AND d.DATEND IS NOT NULL
UNION ALL
SELECT 'trailer', d.KPRIC, NVL(TRIM(v.NVADOK), TO_CHAR(d.KVADOK)), d.DATEND, v.DAYEND
  FROM PERSONA.TDOKP d LEFT JOIN PERSONA.TVADOK v ON v.KVADOK = d.KVADOK
 WHERE NVL(d.ARCH, 0) = 0 AND d.DATEND IS NOT NULL
UNION ALL
SELECT 'driver', s.ID, 'MED', s.MED, NULL FROM PERSONA.TSOTR s WHERE s.MED IS NOT NULL
UNION ALL
SELECT 'driver', s.ID, 'MEDSPR', s.MEDSPR, NULL FROM PERSONA.TSOTR s WHERE s.MEDSPR IS NOT NULL
UNION ALL
SELECT 'driver', s.ID, 'VOD_MEJ', s.VOD_MEJ, NULL FROM PERSONA.TSOTR s WHERE s.VOD_MEJ IS NOT NULL
UNION ALL
SELECT 'driver', s.ID, 'VIEZD', s.VIEZD, NULL FROM PERSONA.TSOTR s WHERE s.VIEZD IS NOT NULL
UNION ALL
SELECT 'driver', s.ID, 'SHENG', s.SHENG, NULL FROM PERSONA.TSOTR s WHERE s.SHENG IS NOT NULL
WITH READ ONLY;
