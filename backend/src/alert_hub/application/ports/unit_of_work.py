"""Порт транзакции: ack сообщения только после commit (NFR-1; AGENTS 3, п. 3)."""

from types import TracebackType
from typing import Protocol, Self


class UnitOfWork(Protocol):
    """Граница транзакции. Всё, что сценарий записал внутри, коммитится вместе или не коммитится вовсе.

    Задачи отправки (scheduled_jobs) пишутся в той же транзакции, что и алерт (AGENTS 3, п. 10).
    """

    async def __aenter__(self) -> Self:
        """Открывает транзакцию."""
        ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Откатывает транзакцию, если не было commit."""
        ...

    async def commit(self) -> None:
        """Фиксирует транзакцию."""
        ...
