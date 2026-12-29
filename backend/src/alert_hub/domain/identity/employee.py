"""Карточка сотрудника и его ID во внешних системах (ТЗ 5.9, 6.1; AGENTS 4, п. 23)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.domain.models.enums import Channel, IdentitySystem


@dataclass(frozen=True, slots=True)
class ExternalIdentity:
    """Связка сотрудника с его ID во внешней системе (tms → TSOTR.ID, truckoffice, telegram, viber, email)."""

    system: IdentitySystem
    external_id: str


@dataclass(frozen=True, slots=True)
class Employee:
    """Сотрудник, ключ — табельный номер TSOTR.TABN (5.9).

    Персональные данные хранятся только здесь и в ExternalIdentity. После псевдонимизации
    full_name, email и phone пустые, а табельный номер остаётся только в виде хэша (AGENTS 4, п. 23).
    """

    id: UUID
    tabn_hash: str
    full_name: str | None
    email: str | None
    phone: str | None
    supervisor_id: UUID | None
    active: bool
    identities: tuple[ExternalIdentity, ...]
    pseudonymized_at: datetime | None = None
    muted_channels: frozenset[Channel] = frozenset()
    """Каналы, которые администратор отключил сотруднику в консоли: по ним уведомления не идут."""
    tms_version: datetime | None = None
    """Когда TMS прочитала последние данные сотрудника: старое событие их не перезапишет (D-15)."""
