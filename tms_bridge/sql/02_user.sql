-- TmsBridge, шаг 2 из 2: пользователь только для чтения четырёх view.
-- Запускать под администратором базы (SYSTEM) в SQL*Plus, SQLcl или SQL Developer (F5).
-- Пароль спросит сам скрипт. В чат и в репозиторий его не писать, хранить в секретах сервера.
SET VERIFY OFF
ACCEPT ro_password CHAR PROMPT 'Password for ALERTHUB_RO: ' HIDE

CREATE USER ALERTHUB_RO IDENTIFIED BY "&ro_password";
GRANT CREATE SESSION TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_TRIP TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_CHANGE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_EMPLOYEE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_DOCUMENT TO ALERTHUB_RO;

UNDEFINE ro_password
