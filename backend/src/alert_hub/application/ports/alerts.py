"""Порты хранения алертов, назначений и журнала (ТЗ 6.1, 6.2; AGENTS 9.2, 9.4)."""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment


class AlertConcurrencyError(Exception):
    """Алерт изменили параллельно (не совпала version): транзакцию нужно повторить (AGENTS 9.2)."""


class AlertRepository(Protocol):
    """Алерты. Изменение — с проверкой version (оптимистичная блокировка, AGENTS 9.2)."""

    async def find_open_by_dedup_key(self, dedup_key: str) -> Alert | None:
        """Ищет открытый алерт с тем же ключом дедупликации (FR-14)."""
        ...

    async def find_latest_by_dedup_key(self, dedup_key: str) -> Alert | None:
        """Последний по времени срабатывания алерт с ключом, открытый или закрытый."""
        ...

    async def list_open_by_trip(self, trip_id: UUID) -> Sequence[Alert]:
        """Открытые алерты рейса (для отмены заказа)."""
        ...

    async def add(self, alert: Alert) -> None:
        """Сохраняет новый алерт."""
        ...

    async def save(self, alert: Alert) -> Alert:
        """Сохраняет изменения алерта, если version не изменилась, и возвращает алерт с новой version.

        Не совпала version — AlertConcurrencyError.
        """
        ...


class AssignmentRepository(Protocol):
    """Получатели алерта (этап 3). Изменение — с проверкой version (AGENTS 9.2)."""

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


class AlertJournalStore(Protocol):
    """Алерты и их журнал в одной транзакции: изменение статуса и запись о нём коммитятся вместе."""

    @property
    def alerts(self) -> AlertRepository:
        """Алерты."""
        ...

    @property
    def timeline(self) -> TimelineWriter:
        """Журнал."""
        ...
