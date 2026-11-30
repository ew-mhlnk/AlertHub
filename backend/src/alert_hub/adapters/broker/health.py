"""Проверка RabbitMQ для /health/ready: открытие и закрытие соединения AMQP."""

import aio_pika


class BrokerProbe:
    """Реализация HealthProbe для RabbitMQ."""

    name = "broker"

    def __init__(self, rabbitmq_url: str, timeout_sec: float) -> None:
        self._rabbitmq_url = rabbitmq_url
        self._timeout_sec = timeout_sec

    async def check(self) -> None:
        """Подключается к брокеру и сразу отключается; ошибка пробрасывается наверх."""
        connection = await aio_pika.connect(self._rabbitmq_url, timeout=self._timeout_sec)
        await connection.close()
