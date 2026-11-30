"""Настройки процесса из переменных окружения (NFR-9: секреты только в окружении или хранилище секретов)."""

import os
from dataclasses import dataclass


class ConfigurationError(Exception):
    """Не задана обязательная переменная окружения."""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"Не задана переменная окружения {name}")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    """Адреса зависимостей и технические параметры процесса.

    Бизнес-параметры (пороги, SLA, получатели) здесь не живут — они в справочниках (FR-11).
    """

    database_url: str
    rabbitmq_url: str
    redis_url: str
    log_level: str = "INFO"
    health_timeout_sec: float = 2.0

    @classmethod
    def from_environment(cls) -> "Settings":
        """Читает настройки из ALERTHUB_* переменных."""
        return cls(
            database_url=_required("ALERTHUB_DATABASE_URL"),
            rabbitmq_url=_required("ALERTHUB_RABBITMQ_URL"),
            redis_url=_required("ALERTHUB_REDIS_URL"),
            log_level=os.environ.get("ALERTHUB_LOG_LEVEL", "INFO"),
            health_timeout_sec=float(os.environ.get("ALERTHUB_HEALTH_TIMEOUT_SEC", "2.0")),
        )
