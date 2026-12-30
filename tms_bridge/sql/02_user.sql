-- TmsBridge, шаг 2 из 2: пользователь только для чтения пяти view.
-- Запускать под администратором базы (SYSTEM), подходит любая программа. Скрипт создаёт пользователя без пароля:
-- войти под ним нельзя, пока пароль не задан отдельной командой.
CREATE USER ALERTHUB_RO NO AUTHENTICATION;
GRANT CREATE SESSION TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_TRIP TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_ORDER TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_CHANGE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_EMPLOYEE TO ALERTHUB_RO;
GRANT SELECT ON PERSONA.V_ALERT_DOCUMENT TO ALERTHUB_RO;
-- Теперь пароль. Уберите два дефиса в начале строки, впишите новый пароль вместо слов в кавычках и выполните её.
-- В чат и в репозиторий пароль не писать, скриншот не присылать, файл с паролем не сохранять.
-- ALTER USER ALERTHUB_RO IDENTIFIED BY "НОВЫЙ_ПАРОЛЬ";
