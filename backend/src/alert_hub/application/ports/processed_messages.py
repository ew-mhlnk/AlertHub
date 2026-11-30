"""Порт дедупликации входящих сообщений по message_id (ТЗ 6.2, NFR-2; AGENTS 9.2)."""

from datetime import datetime
from typing import Protocol
from uuid import UUID


class ProcessedMessageRegistry(Protocol):
    """Реестр обработанных сообщений. Регистрация атомарна (INSERT ... ON CONFLICT DO NOTHING)."""

    async def register(self, message_id: UUID, message_time: datetime) -> bool:
        """Отмечает сообщение обработанным в текущей транзакции.

        Возвращает True, если сообщение новое, и False, если оно уже было обработано (дубль).
        message_time — время из самого сообщения (recorded_at / occurred_at): у копий оно одинаково,
        поэтому дубль попадает в ту же партицию таблицы и ловится уникальным ключом.
        """
        ...
