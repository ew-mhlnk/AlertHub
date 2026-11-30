"""Точка входа воркеров: python -m alert_hub.workers.

На этапе 0 воркер объявляет топологию RabbitMQ и ждёт сигнала остановки.
Consumers pft.telemetry и tms.events подключаются на этапе 1, планировщик scheduled_jobs — на этапе 4.
"""

import asyncio
import signal

import structlog

from alert_hub.adapters.broker.declare_topology import declare_topology
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.config import Settings

logger = structlog.get_logger(__name__)


async def run() -> None:
    """Объявляет топологию и работает до SIGTERM/SIGINT (graceful shutdown, AGENTS 9.3)."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    await declare_topology(settings.rabbitmq_url)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)
    logger.info("workers_started")
    await stop.wait()
    logger.info("workers_stopped")


def main() -> None:
    """Запуск из командной строки."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
