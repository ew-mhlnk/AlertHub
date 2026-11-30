"""Порты брокера: входящее сообщение с ручным ack/nack и публикация с подтверждением (NFR-1; 5.1)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol


class IncomingMessage(Protocol):
    """Сообщение из очереди. ack — только после коммита результата в БД (AGENTS 3, п. 3)."""

    @property
    def routing_key(self) -> str:
        """Routing key, по нему выбирается схема контракта."""
        ...

    @property
    def body(self) -> bytes:
        """Сырое тело сообщения."""
        ...

    @property
    def headers(self) -> Mapping[str, str]:
        """Заголовки (в том числе X-Trace-Id)."""
        ...

    async def ack(self) -> None:
        """Подтверждает обработку."""
        ...

    async def reject_to_dead_letter(self) -> None:
        """Отправляет сообщение в DLQ без повтора (битый формат, лимит попыток)."""
        ...

    async def requeue(self) -> None:
        """Возвращает сообщение в очередь для повтора (временный сбой)."""
        ...


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    """Сообщение для публикации: persistent, с publisher confirms."""

    exchange: str
    routing_key: str
    body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)


class MessagePublisher(Protocol):
    """Публикация в брокер. Возвращает управление только после подтверждения брокером."""

    async def publish(self, message: OutgoingMessage) -> None:
        """Публикует сообщение и ждёт publisher confirm."""
        ...
