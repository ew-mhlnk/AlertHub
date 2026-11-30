"""Точка входа воркеров: python -m alert_hub.workers.

Этап 1: consumer pft.telemetry, дозапрос пропусков, сверка с PFT и сброс LastSeen.
Этап 2: consumer tms.events, правила FR-1…FR-4 и алерты. Уведомления и эскалации — следующие этапы.
"""

import asyncio
import signal

import structlog

from alert_hub.adapters.broker.declare_topology import declare_topology
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.config import IngestionSettings, Settings
from alert_hub.workers.ingestion import build_ingestion_worker

logger = structlog.get_logger(__name__)


async def run() -> None:
    """Объявляет топологию и работает до SIGTERM/SIGINT (graceful shutdown, AGENTS 9.3)."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    await declare_topology(settings.rabbitmq_url)
    worker = build_ingestion_worker(settings, IngestionSettings.from_environment())
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    logger.info("workers_started")
    await worker.run(stop)
    logger.info("workers_stopped")


def main() -> None:
    """Запуск из командной строки."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
