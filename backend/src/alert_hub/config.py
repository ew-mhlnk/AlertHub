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


def contracts_dir() -> Path:
    """Каталог контрактов: ALERTHUB_CONTRACTS_DIR или contracts/ рабочей копии."""
    return Path(os.environ.get("ALERTHUB_CONTRACTS_DIR", str(_DEVELOPMENT_CONTRACTS_DIR)))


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
    consumer_lanes: int = 8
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
            consumer_lanes=int(os.environ.get("ALERTHUB_CONSUMER_LANES", "8")),
            last_seen_flush_interval_sec=float(os.environ.get("ALERTHUB_LAST_SEEN_FLUSH_INTERVAL_SEC", "60")),
        )


@dataclass(frozen=True, slots=True)
class SecuritySettings:
    """Ключ HMAC для хэшей токенов ссылок, ключей API и табельных номеров (ТЗ 6.2; AGENTS 3, п. 8; NFR-9).

    В production — из хранилища секретов. Смена ключа делает недействительными выданные ссылки и ключи API.
    """

    hash_key: str
    reaction_url_base: str

    @classmethod
    def from_environment(cls) -> "SecuritySettings":
        """ALERTHUB_HASH_KEY обязателен; адрес страницы реакции по умолчанию — локальная консоль."""
        return cls(
            hash_key=_required("ALERTHUB_HASH_KEY"),
            reaction_url_base=os.environ.get("ALERTHUB_REACTION_URL_BASE", "http://localhost:8080/r/"),
        )


@dataclass(frozen=True, slots=True)
class DocumentsSettings:
    """Адрес read-only эндпоинта документов TmsBridge и таймаут (ТЗ 5.8; AGENTS 4, п. 9: 3 секунды).

    Нужен и API (синхронный POST /checks/trip), и воркеру (проверки после событий рейса и по расписанию).
    """

    tms_bridge_url: str
    contracts_dir: Path
    timeout_sec: float = 3.0
    parameters_cache_ttl_sec: float = 30.0

    @classmethod
    def from_environment(cls) -> "DocumentsSettings":
        """ALERTHUB_TMS_BRIDGE_URL обязателен."""
        return cls(
            tms_bridge_url=_required("ALERTHUB_TMS_BRIDGE_URL"),
            contracts_dir=Path(os.environ.get("ALERTHUB_CONTRACTS_DIR", str(_DEVELOPMENT_CONTRACTS_DIR))),
            timeout_sec=float(os.environ.get("ALERTHUB_TMS_BRIDGE_TIMEOUT_SEC", "3")),
        )


@dataclass(frozen=True, slots=True)
class HeartbeatSettings:
    """Внешний «пульс» (AGENTS 4, п. 26). url = None — пульс не отправляется (локальная разработка)."""

    url: str | None
    interval_sec: float = 60.0
    timeout_sec: float = 5.0

    @classmethod
    def from_environment(cls) -> "HeartbeatSettings":
        """ALERTHUB_HEARTBEAT_URL и ALERTHUB_HEARTBEAT_INTERVAL_SEC (по умолчанию раз в минуту)."""
        url = os.environ.get("ALERTHUB_HEARTBEAT_URL", "").strip() or None
        return cls(url=url, interval_sec=float(os.environ.get("ALERTHUB_HEARTBEAT_INTERVAL_SEC", "60")))
