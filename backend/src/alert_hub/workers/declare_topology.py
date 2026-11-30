"""Разовое объявление топологии RabbitMQ: python -m alert_hub.workers.declare_topology.

В Docker Compose запускается до заглушек, чтобы их первые сообщения не ушли в exchange без очередей.
"""

import asyncio

from alert_hub.adapters.broker.declare_topology import declare_topology
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.config import Settings


def main() -> None:
    """Читает адрес брокера из окружения и объявляет exchanges и очереди."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    asyncio.run(declare_topology(settings.rabbitmq_url))


if __name__ == "__main__":
    main()
