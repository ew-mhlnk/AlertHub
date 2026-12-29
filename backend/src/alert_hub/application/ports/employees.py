"""Порты сотрудников: поиск по внешнему ID и синхронизация из снимка рейса TMS (ТЗ 5.9, 7.3; AGENTS 4, п. 23)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.enums import IdentitySystem, RecipientRole


@dataclass(frozen=True, slots=True)
class EmployeeCard:
    """Данные карточки из TMS. tabn_hash — HMAC табельного номера: ключ карточки (5.9)."""

    tabn_hash: str
    tabn: str
    full_name: str | None
    email: str | None
    phone: str | None


@dataclass(frozen=True, slots=True)
class Employment:
    """Работает ли сотрудник и кем: код должности TMS и время чтения этих данных (D-15, D-16)."""

    position_code: str | None
    active: bool
    version: datetime
    position_title: str | None = None


class EmployeeRepository(Protocol):
    """Карточки сотрудников и их внешние ID. Персональные данные — только здесь (AGENTS 4, п. 23)."""

    async def find_by_external_id(self, system: IdentitySystem, external_id: str) -> Employee | None:
        """Ищет сотрудника по ID во внешней системе (employee_ref в API, chat_id Telegram, ID Viber)."""
        ...

    async def get(self, employee_id: UUID) -> Employee | None:
        """Ищет сотрудника по внутреннему ID."""
        ...

    async def find_by_tabn(self, tabn_hash: str) -> Employee | None:
        """Ищет сотрудника по хэшу табельного номера и до конца транзакции не даёт другим завести тот же номер.

        Без блокировки два рейса с дублем номера, пришедшие одновременно, оба увидели бы «номер свободен» (9.2).
        """
        ...

    async def upsert_card(self, card: EmployeeCard) -> UUID:
        """Создаёт карточку по табельному номеру или обновляет ФИО и контакты; возвращает id сотрудника.

        Псевдонимизированная карточка не оживает: её контакты не восстанавливаются (AGENTS 4, п. 23).
        """
        ...

    async def save_employment(self, employee_id: UUID, employment: Employment) -> None:
        """Записывает должность и признак «работает». Неактивный сотрудник уведомлений не получает (5.9)."""
        ...

    async def external_ids(self, employee_id: UUID, system: IdentitySystem) -> Sequence[str]:
        """ID сотрудника во внешней системе (например, все TSOTR.ID с этим табельным номером)."""
        ...

    async def link_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str) -> UUID:
        """Связывает внешний ID с сотрудником, если он свободен; возвращает id сотрудника, которому он принадлежит."""
        ...


@dataclass(frozen=True, slots=True)
class Responsible:
    """Ответственный по рейсу: сотрудник и его роль в рейсе (TripResponsible, 6.1)."""

    employee_id: UUID
    role: RecipientRole


class TripResponsibleRepository(Protocol):
    """Ответственные по рейсу из TMS: по ним назначаются водитель и менеджер (FR-30; AGENTS 4, п. 11)."""

    async def replace(self, trip_id: UUID, responsibles: Sequence[Responsible]) -> None:
        """Заменяет список ответственных рейса последним снимком TMS."""
        ...
