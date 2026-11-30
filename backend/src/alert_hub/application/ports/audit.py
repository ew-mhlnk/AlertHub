"""Порт журнала действий AuditLog: только добавление (AGENTS 4, пп. 21, 22, 31)."""

from dataclasses import dataclass, field
from typing import Protocol

from alert_hub.domain.journal.timeline import Actor


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """Административное действие: кто, что, над чем и почему (ручное закрытие, режим обслуживания, ...)."""

    actor: Actor
    action: str
    target_type: str
    target_id: str
    reason: str | None = None
    details: tuple[tuple[str, str], ...] = field(default_factory=tuple)


class AuditLogWriter(Protocol):
    """Журнал audit_log. Методов изменения нет: права БД и триггер запрещают UPDATE/DELETE (AGENTS 3, п. 12)."""

    async def append(self, record: AuditRecord) -> None:
        """Добавляет запись в текущей транзакции."""
        ...
