"""Воркер уведомлений: настройки каналов из окружения и очередь на каждый канал (FR-50; NFR-9; AGENTS 9.3)."""

import asyncio

import pytest
import structlog

from alert_hub.config_channels import ChannelSettings
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.workers.notifications import (
    NOTIFICATION_CHANNELS,
    ChannelQueue,
    NotificationWorker,
    build_channel_queues,
)
from helpers.notification_stack import NotificationScene


def test_channels_without_settings_are_not_connected(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SMTP_HOST", "TELEGRAM_BOT_TOKEN", "VIBER_BOT_TOKEN", "TRUCKOFFICE_BASE_URL"):
        monkeypatch.delenv(f"ALERTHUB_{name}", raising=False)
    settings = ChannelSettings.from_environment()
    assert (settings.mail, settings.telegram, settings.viber, settings.truckoffice) == (None, None, None, None)


def test_channel_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    environment = {
        "ALERTHUB_SMTP_HOST": "smtp.local", "ALERTHUB_SMTP_PORT": "2525", "ALERTHUB_SMTP_STARTTLS": "true",
        "ALERTHUB_SMTP_USERNAME": " ", "ALERTHUB_TELEGRAM_BOT_TOKEN": "tg", "ALERTHUB_TELEGRAM_WEBHOOK_SECRET": "s",
        "ALERTHUB_VIBER_BOT_TOKEN": "vb", "ALERTHUB_VIBER_API_BASE": "http://mock/viber/",
        "ALERTHUB_TRUCKOFFICE_BASE_URL": "http://to/", "ALERTHUB_TRUCKOFFICE_API_KEY": "k",
        "ALERTHUB_CHANNEL_TIMEOUT_SEC": "3",
    }  # fmt: skip
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    settings = ChannelSettings.from_environment()
    assert settings.mail is not None and (settings.mail.port, settings.mail.starttls) == (2525, True)
    assert settings.mail.username is None  # пробелы — как не задано
    assert settings.telegram is not None and settings.telegram.api_base == "https://api.telegram.org"
    assert settings.telegram.webhook_secret == "s"
    assert settings.viber is not None and settings.viber.api_base == "http://mock/viber"
    assert settings.truckoffice is not None and settings.truckoffice.base_url == "http://to"
    assert settings.timeout_sec == 3


def test_truckoffice_needs_both_address_and_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALERTHUB_TRUCKOFFICE_BASE_URL", "http://to")
    monkeypatch.delenv("ALERTHUB_TRUCKOFFICE_API_KEY", raising=False)
    assert ChannelSettings.from_environment().truckoffice is None


async def test_worker_runs_every_channel_queue_until_stopped() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(Channel.MAIL, Channel.TELEGRAM)
    await scene.open_alert()
    queues = build_channel_queues(scene.parts())
    assert [queue.channel for queue in queues] == list(NOTIFICATION_CHANNELS)
    closed: list[str] = []

    async def close() -> None:
        closed.append("engine")

    worker = NotificationWorker(queues, batch_size=10, poll_interval_sec=0.01, closers=[close])
    stop = asyncio.Event()
    running = asyncio.create_task(worker.run(stop))
    for _ in range(100):
        if scene.channels[Channel.MAIL].sent and scene.channels[Channel.TELEGRAM].sent:
            break
        await asyncio.sleep(0.01)
    stop.set()
    await asyncio.wait_for(running, timeout=1)
    assert len(scene.channels[Channel.MAIL].sent) == len(scene.channels[Channel.TELEGRAM].sent) == 1
    assert closed == ["engine"]


class _BrokenQueue:
    """Очередь, у которой падает БД; после второго круга останавливает воркер."""

    def __init__(self, stop: asyncio.Event) -> None:
        self.calls = 0
        self.stop = stop

    async def execute(self, limit: int) -> int:
        self.calls += 1
        if self.calls == 2:
            self.stop.set()
        raise ConnectionError("database is down")


async def test_queue_survives_database_failure() -> None:
    stop = asyncio.Event()
    broken = _BrokenQueue(stop)
    worker = NotificationWorker((ChannelQueue(Channel.MAIL, broken),), 10, 0.01)  # type: ignore[arg-type]
    with structlog.testing.capture_logs() as logs:
        await asyncio.wait_for(worker.run(stop), timeout=1)
    assert broken.calls == 2
    assert any(entry["event"] == "notification_queue_failed" for entry in logs)
