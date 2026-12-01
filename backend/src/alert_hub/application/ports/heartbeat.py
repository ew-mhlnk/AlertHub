"""Порт внешнего «пульса»: Alert Hub раз в минуту сообщает о себе во внешний мониторинг (AGENTS 4, п. 26).

Пропал пульс — внешний мониторинг (Alertmanager или аналог с отдельным от Alert Hub каналом оповещения)
поднимает дежурных, даже если Alert Hub лежит целиком и сам ничего отправить не может.
"""

from datetime import datetime
from typing import Protocol


class HeartbeatSender(Protocol):
    """Отправка пульса во внешний мониторинг."""

    async def send(self) -> None:
        """Сбой отправки — исключение."""
        ...


class HeartbeatLog(Protocol):
    """Когда пульс последний раз ушёл успешно: для метрики alerthub_heartbeat_age_seconds."""

    async def mark_sent(self, at: datetime) -> None:
        """Запоминает время успешной отправки."""
        ...
