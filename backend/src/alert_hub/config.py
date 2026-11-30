"""Настройки процесса из переменных окружения (NFR-9: секреты только в окружении или хранилище секретов)."""

import os
from dataclasses import dataclass
from pathlib import Path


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


_DEVELOPMENT_CONTRACTS_DIR = Path(__file__).resolve().parents[3] / "contracts"
"""contracts/ в рабочей копии репозитория. В Docker-образе путь задаёт ALERTHUB_CONTRACTS_DIR."""


@dataclass(frozen=True, slots=True)
class IngestionSettings:
    """Технические параметры воркера приёма данных PFT (этап 1).

    Это не бизнес-пороги: пороги часов, сброса seq и периодичность сверки — в справочнике parameters (FR-11).
    """

    pft_base_url: str
    contracts_dir: Path
    pft_timeout_sec: float = 10.0
    gap_page_size: int = 500
    consumer_prefetch: int = 50
    jobs_poll_interval_sec: float = 1.0
    jobs_batch_size: int = 20
    job_lease_sec: float = 600.0
    last_seen_flush_interval_sec: float = 60.0
    parameters_cache_ttl_sec: float = 30.0

    @classmethod
    def from_environment(cls) -> "IngestionSettings":
        """Читает ALERTHUB_PFT_* и прочие переменные; адрес PFT обязателен."""
        return cls(
            pft_base_url=_required("ALERTHUB_PFT_BASE_URL"),
            contracts_dir=Path(os.environ.get("ALERTHUB_CONTRACTS_DIR", str(_DEVELOPMENT_CONTRACTS_DIR))),
            pft_timeout_sec=float(os.environ.get("ALERTHUB_PFT_TIMEOUT_SEC", "10")),
            jobs_poll_interval_sec=float(os.environ.get("ALERTHUB_JOBS_POLL_INTERVAL_SEC", "1")),
            last_seen_flush_interval_sec=float(os.environ.get("ALERTHUB_LAST_SEEN_FLUSH_INTERVAL_SEC", "60")),
        )
