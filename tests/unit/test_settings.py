"""Настройки берутся только из окружения (NFR-9): нет переменной — понятная ошибка, а не тихий дефолт."""

from pathlib import Path

import pytest

from alert_hub.config import ConfigurationError, IngestionSettings, Settings


def test_missing_required_variable_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALERTHUB_DATABASE_URL", "postgresql+asyncpg://u:p@db/alerthub")
    monkeypatch.setenv("ALERTHUB_RABBITMQ_URL", "amqp://u:p@mq/")
    monkeypatch.delenv("ALERTHUB_REDIS_URL", raising=False)
    with pytest.raises(ConfigurationError, match="ALERTHUB_REDIS_URL"):
        Settings.from_environment()


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALERTHUB_DATABASE_URL", "postgresql+asyncpg://u:p@db/alerthub")
    monkeypatch.setenv("ALERTHUB_RABBITMQ_URL", "amqp://u:p@mq/")
    monkeypatch.setenv("ALERTHUB_REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("ALERTHUB_HEALTH_TIMEOUT_SEC", "3.5")
    settings = Settings.from_environment()
    assert settings.redis_url == "redis://cache:6379/0"
    assert settings.health_timeout_sec == 3.5


def test_ingestion_settings_require_pft_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALERTHUB_PFT_BASE_URL", raising=False)
    with pytest.raises(ConfigurationError, match="ALERTHUB_PFT_BASE_URL"):
        IngestionSettings.from_environment()


def test_ingestion_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALERTHUB_PFT_BASE_URL", "http://pft:8081")
    monkeypatch.setenv("ALERTHUB_CONTRACTS_DIR", "/app/contracts")
    settings = IngestionSettings.from_environment()
    assert settings.pft_base_url == "http://pft:8081"
    assert settings.contracts_dir == Path("/app/contracts")
