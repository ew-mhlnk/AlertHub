"""Порты хранения алертов, назначений и журнала (ТЗ 6.1, 6.2; AGENTS 9.2, 9.4)."""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment


class AlertRepository(Protocol):
    """Алерты и их назначения. Изменение — с блокировкой строки или по version (AGENTS 9.2)."""

    async def get_for_update(self, alert_id: UUID) -> Alert:
        """Загружает алерт с блокировкой строки до конца транзакции."""
        ...

    async def find_open_by_dedup_key(self, dedup_key: str) -> Alert | None:
        """Ищет открытый алерт с тем же ключом дедупликации (FR-14)."""
        ...

    async def add(self, alert: Alert) -> None:
        """Сохраняет новый алерт."""
        ...

    async def save(self, alert: Alert) -> None:
        """Сохраняет изменения алерта (проверяя version)."""
        ...

    async def list_assignments(self, alert_id: UUID) -> Sequence[AlertAssignment]:
        """Возвращает всех получателей алерта."""
        ...

    async def add_assignment(self, assignment: AlertAssignment) -> None:
        """Сохраняет нового получателя."""
        ...

    async def save_assignment(self, assignment: AlertAssignment) -> None:
        """Сохраняет изменения получателя (проверяя version)."""
        ...


class TimelineWriter(Protocol):
    """Журнал алерта: только добавление. Методов изменения и удаления нет намеренно (AGENTS 9.4)."""

    async def append(self, entry: TimelineEntry) -> None:
        """Добавляет запись в журнал в текущей транзакции."""
        ...
