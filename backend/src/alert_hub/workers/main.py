"""Точка входа воркеров: python -m alert_hub.workers.

Этап 1: consumer pft.telemetry, дозапрос пропусков, сверка с PFT и сброс LastSeen.
Этап 2: consumer tms.events, правила FR-1…FR-4 и алерты.
Этап 3: очереди уведомлений по каналам (FR-50, FR-51).
Этап 4: таймеры эскалации из scheduled_jobs (FR-40…FR-44; NFR-4, NFR-5).
Этап 5: контроль молчания (FR-7…FR-10, FR-15, FR-16).
Этап 6: проверка документов после событий рейса и раз в сутки (FR-5, FR-6, FR-22).
Этап 7: сроки хранения (retention) и внешний «пульс» раз в минуту (AGENTS 4, пп. 23, 26).
"""

import asyncio
import signal

import structlog

from alert_hub.adapters.broker.declare_topology import declare_topology
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.config import DocumentsSettings, HeartbeatSettings, IngestionSettings, SecuritySettings, Settings
from alert_hub.config_channels import ChannelSettings
from alert_hub.workers.heartbeat_wiring import build_heartbeat
from alert_hub.workers.ingestion import build_ingestion_worker
from alert_hub.workers.notifications import build_notification_worker

logger = structlog.get_logger(__name__)


async def run() -> None:
    """Объявляет топологию и работает до SIGTERM/SIGINT (graceful shutdown, AGENTS 9.3)."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    await declare_topology(settings.rabbitmq_url)
    ingestion = IngestionSettings.from_environment()
    security = SecuritySettings.from_environment()
    worker = build_ingestion_worker(settings, ingestion, security, DocumentsSettings.from_environment())
    notifier = build_notification_worker(settings, ingestion, security, ChannelSettings.from_environment())
    heartbeat = build_heartbeat(settings, HeartbeatSettings.from_environment())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    logger.info("workers_started")
    loops = [worker.run(stop), notifier.run(stop), *([] if heartbeat is None else [heartbeat.run(stop)])]
    await asyncio.gather(*loops)
    logger.info("workers_stopped")


def main() -> None:
    """Запуск из командной строки."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
