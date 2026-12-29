"""Настройки TmsBridge из переменных окружения. Пароли — только из окружения или хранилища секретов (NFR-9)."""

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo


class ConfigurationError(Exception):
    """Не задана обязательная переменная или её значение не подходит."""


@dataclass(frozen=True, slots=True)
class OracleSettings:
    """Подключение к Oracle под пользователем только для чтения. Пароль не попадает в repr и в логи."""

    dsn: str
    user: str
    password: str = field(repr=False)
    timeout_ms: int = 30_000
    documents_timeout_ms: int = 2_500
    """Alert Hub ждёт документы 3 с (AGENTS 4, п. 9): запрос к Oracle должен сдаться раньше."""


@dataclass(frozen=True, slots=True)
class SyncSettings:
    """Ритм чтения TMS.

    poll_sec — как часто смотреть аудит; audit_window_sec — за какой срок (с запасом на поздний коммит);
    quiet_sec и max_wait_sec — сколько ждать тишины по рейсу; full_sync_sec — как часто перечитывать все
    открытые рейсы (D-12); trip_max_age_days — рейсы и заказы старше не берём: в TMS есть забытые открытые.
    """

    poll_sec: float = 4.0
    audit_window_sec: float = 120.0
    quiet_sec: float = 6.0
    max_wait_sec: float = 30.0
    full_sync_sec: float = 60.0
    trip_max_age_days: int = 60
    employee_sync_sec: float = 600.0
    """Как часто перечитывать всех сотрудников: аудита у них нет, а меняются они редко (D-15)."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Все настройки процесса. tms_zone — в каком поясе TMS хранит даты: сейчас всегда Минск."""

    oracle: OracleSettings
    rabbitmq_url: str = field(repr=False)
    state_database_url: str = field(repr=False)
    tms_zone: ZoneInfo
    sync: SyncSettings
    log_level: str = "INFO"

    @classmethod
    def from_environment(cls) -> "Settings":
        """Читает TMS_BRIDGE_*. Нет обязательной переменной — ConfigurationError при старте, а не в работе."""
        sync = SyncSettings(
            poll_sec=_positive("TMS_BRIDGE_POLL_SEC", 4.0),
            audit_window_sec=_positive("TMS_BRIDGE_AUDIT_WINDOW_SEC", 120.0),
            quiet_sec=_positive("TMS_BRIDGE_QUIET_SEC", 6.0),
            max_wait_sec=_positive("TMS_BRIDGE_MAX_WAIT_SEC", 30.0),
            full_sync_sec=_positive("TMS_BRIDGE_FULL_SYNC_SEC", 60.0),
            employee_sync_sec=_positive("TMS_BRIDGE_EMPLOYEE_SYNC_SEC", 600.0),
            trip_max_age_days=int(_positive("TMS_BRIDGE_TRIP_MAX_AGE_DAYS", 60)),
        )
        return cls(
            oracle=OracleSettings(
                dsn=_required("TMS_BRIDGE_ORACLE_DSN"),
                user=os.environ.get("TMS_BRIDGE_ORACLE_USER", "ALERTHUB_RO"),
                password=_required("TMS_BRIDGE_ORACLE_PASSWORD"),
            ),
            rabbitmq_url=_required("TMS_BRIDGE_RABBITMQ_URL"),
            state_database_url=_required("TMS_BRIDGE_DATABASE_URL"),
            tms_zone=ZoneInfo(os.environ.get("TMS_BRIDGE_TMS_ZONE", "Europe/Minsk")),
            sync=sync,
            log_level=os.environ.get("TMS_BRIDGE_LOG_LEVEL", "INFO"),
        )


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"Не задана переменная окружения {name}")
    return value


def _positive(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError as error:
        raise ConfigurationError(f"{name} должна быть числом") from error
    if value <= 0:
        raise ConfigurationError(f"{name} должна быть больше нуля")
    return value
