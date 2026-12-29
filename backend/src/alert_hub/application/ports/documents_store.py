"""Порты проверки документов рейса: параметры справочника и транзакция записи результата (FR-5, FR-6, FR-20…FR-22).

AGENTS 4, п. 9: результат каждой проверки — в AlertTimeline алерта или, без проблем, в AuditLog.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import tzinfo
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.audit import AuditLogWriter
from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.ports.trips import TripRepository
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.domain.models.document import DocumentType
from alert_hub.domain.rules.document_check import WarnDaysPolicy


@dataclass(frozen=True, slots=True)
class DocumentsParameters:
    """Параметры из справочника parameters (FR-11).

    zone — часовой пояс дат документов TMS; warn — сроки предупреждения для дат без TVADOK.DAYEND;
    daily_check_hour — в котором часу (по zone) идёт ежесуточная проверка активных рейсов (ТЗ 5.8);
    unchecked — типы, которые в консоли выключены (D-23).
    """

    zone: tzinfo
    warn: WarnDaysPolicy
    daily_check_hour: int
    unchecked: frozenset[DocumentType] = frozenset()


class DocumentsParametersSource(Protocol):
    """Чтение параметров проверки документов."""

    async def load(self) -> DocumentsParameters:
        """Текущие параметры. Нет ключа — MissingParameterError."""
        ...


class DocumentChecksReader(Protocol):
    """Что нужно знать о прошлых проверках."""

    async def latest_documents(self, alert_id: UUID) -> str | None:
        """Список проблемных документов из последней записи журнала алерта, где он есть (None — нет записей)."""
        ...

    async def open_trip_ids(self) -> Sequence[str]:
        """Номера TMS всех открытых рейсов — для ежесуточной проверки (ТЗ 5.8)."""
        ...


class DocumentsStore(TechnicalAlertStore, Protocol):
    """Всё, что пишет проверка документов, в одной транзакции: алерты, журнал, получатели, AuditLog."""

    @property
    def trips(self) -> TripRepository:
        """Рейсы: внутренний id рейса для алерта и участники рейса для проверки по расписанию."""
        ...

    @property
    def audit(self) -> AuditLogWriter:
        """Проверка без проблем пишется сюда (AGENTS 4, п. 9)."""
        ...

    @property
    def document_checks(self) -> DocumentChecksReader:
        """Прошлые проверки."""
        ...


class DocumentsUnitOfWork(UnitOfWork, DocumentsStore, Protocol):
    """Транзакция проверки документов."""


DocumentsUnitOfWorkFactory = Callable[[], DocumentsUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""
