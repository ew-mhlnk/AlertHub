"""Порты хранения алертов, назначений, журнала и справочника типов (ТЗ 6.1, 6.2; AGENTS 3, п. 10; 9.2, 9.4)."""

from collections.abc import Mapping, Sequence
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.recipients import RecipientDirectory
from alert_hub.application.ports.scheduled_jobs import ScheduledJobQueue
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.alert import Alert, AlertAssignment


class AlertConcurrencyError(Exception):
    """Алерт или назначение изменили параллельно (не совпала version): транзакцию нужно повторить (AGENTS 9.2)."""


class AlertRepository(Protocol):
    """Алерты. Изменение — с проверкой version (оптимистичная блокировка, AGENTS 9.2)."""

    async def get(self, alert_id: UUID) -> Alert | None:
        """Алерт по id без блокировки (для чтения)."""
        ...

    async def lock(self, alert_id: UUID) -> Alert | None:
        """Алерт по id с блокировкой строки до конца транзакции (SELECT ... FOR UPDATE).

        Реакция сотрудника, ручное закрытие и запись доставки одного алерта идут строго по очереди,
        поэтому одновременная реакция двух получателей не теряет ни одну из них (AGENTS 9.2).
        """
        ...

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
    """Получатели алерта (FR-30, FR-31). Изменение — с проверкой version (AGENTS 9.2)."""

    async def get_assignment(self, assignment_id: UUID) -> AlertAssignment | None:
        """Назначение по id."""
        ...

    async def list_assignments(self, alert_id: UUID) -> Sequence[AlertAssignment]:
        """Все получатели алерта в порядке назначения."""
        ...

    async def add_assignment(self, assignment: AlertAssignment) -> None:
        """Сохраняет нового получателя."""
        ...

    async def save_assignment(self, assignment: AlertAssignment) -> AlertAssignment:
        """Сохраняет реакцию получателя, если version не изменилась; возвращает его с новой version.

        Не совпала version — AlertConcurrencyError.
        """
        ...


class TimelineWriter(Protocol):
    """Журнал алерта: только добавление. Методов изменения и удаления нет намеренно (AGENTS 9.4)."""

    async def append(self, entry: TimelineEntry) -> None:
        """Добавляет запись в журнал в текущей транзакции."""
        ...


class AlertTypeCatalog(Protocol):
    """Справочник alert_types и его текущая ревизия (FR-11; AGENTS 4, п. 22)."""

    async def load_active(self) -> Mapping[str, AlertType]:
        """Активные типы по коду."""
        ...

    async def get(self, code: str) -> AlertType | None:
        """Тип по коду, даже если его потом выключили: по нему живут уже открытые алерты."""
        ...

    async def revision(self) -> int:
        """Текущая ревизия справочника: её запоминает новый алерт."""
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


class AlertsStore(AlertJournalStore, Protocol):
    """Всё, что меняется при создании алерта и реакции на него, в одной транзакции.

    Алерт, его получатели и задачи отправки уведомлений коммитятся вместе: уведомление не теряется
    между коммитом алерта и отправкой, и внешний API из транзакции не вызывается (AGENTS 3, п. 10).
    """

    @property
    def assignments(self) -> AssignmentRepository:
        """Получатели алертов."""
        ...

    @property
    def recipients(self) -> RecipientDirectory:
        """Матрица получателей и кто сейчас в каждой роли (FR-30; AGENTS 4, п. 11)."""
        ...

    @property
    def jobs(self) -> ScheduledJobQueue:
        """Отложенные задачи: отправка уведомлений, повторы (AGENTS 3, пп. 5, 10)."""
        ...

    @property
    def alert_types(self) -> AlertTypeCatalog:
        """Справочник типов алертов."""
        ...
