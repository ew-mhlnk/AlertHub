-- TmsBridge, шаг 2 из 2: пользователь только для чтения пяти view.
-- Запускать под администратором базы (SYSTEM). В DBeaver: Alt+X, пароль он спросит в окне (переменная ro_password).
-- Пароль придумать новый, без кавычек. В чат и в репозиторий его не писать, хранить в секретах сервера.
-- Скриншот этого запуска не присылать: DBeaver показывает в статистике текст запроса вместе с паролем.
CREATE USER ALERTHUB_RO IDENTIFIED BY "${ro_password}";
GRANT CREATE SESSION TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_TRIP TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_ORDER TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_CHANGE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_EMPLOYEE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_DOCUMENT TO ALERTHUB_RO;
