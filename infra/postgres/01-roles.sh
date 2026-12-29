#!/bin/sh
# Создаёт роли и базу Alert Hub при первом запуске контейнера PostgreSQL (AGENTS 4, п. 31).
#   alerthub_owner     — владелец схемы, под ним идут миграции;
#   alerthub_app       — API и воркеры: на журналах только INSERT и SELECT;
#   tms_bridge         — память TmsBridge: только своя схема, таблиц Alert Hub не видит;
#   alerthub_retention — плановая очистка по срокам: удаляет старые партиции (член alerthub_owner).
# Пароли приходят из переменных окружения (локально — значения по умолчанию из docker-compose.yml).
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v owner_password="$ALERTHUB_OWNER_PASSWORD" \
  -v app_password="$ALERTHUB_APP_PASSWORD" \
  -v bridge_password="${TMS_BRIDGE_DB_PASSWORD:-tms-bridge-local}" <<'SQL'
CREATE ROLE alerthub_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE alerthub_app LOGIN PASSWORD :'app_password';
CREATE ROLE tms_bridge LOGIN PASSWORD :'bridge_password';
CREATE ROLE alerthub_retention NOLOGIN IN ROLE alerthub_owner;
CREATE DATABASE alerthub OWNER alerthub_owner;
REVOKE ALL ON DATABASE alerthub FROM PUBLIC;
GRANT CONNECT ON DATABASE alerthub TO alerthub_app, tms_bridge;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname alerthub <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO alerthub_owner;
CREATE SCHEMA tms_bridge AUTHORIZATION tms_bridge;
SQL
