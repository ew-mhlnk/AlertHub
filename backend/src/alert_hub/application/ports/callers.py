"""Кто вызывает /api/v1: клиент API по ключу или пользователь консоли по OIDC (ТЗ 7.2; AGENTS 1; 4, п. 21)."""

from dataclasses import dataclass

from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class Caller:
    """Автор запроса с его правами по данным.

    identity_system — от имени сотрудников какой системы клиент может присылать реакции (п. 21).
    Оператор консоли — сотрудник компании: он подтверждает реакцию за получателя любой системы
    (например, водитель дозвонился диспетчеру), а то, что сотрудник — получатель алерта, проверяется как обычно.
    """

    actor: Actor
    identity_system: IdentitySystem | None
    acts_for_any_system: bool = False
    reads_all_employees: bool = False
    """Видит «мои алерты» любого сотрудника: клиент со scope alerts:read:all или пользователь консоли (п. 21)."""

    @property
    def key(self) -> str:
        """Устойчивый ключ автора: для лимита запросов и ключей идемпотентности (`api_client:<id>`, `user:<sub>`)."""
        return f"{self.actor.type.value}:{self.actor.id}"

    def may_act_for(self, system: IdentitySystem) -> bool:
        """Может ли автор действовать от имени сотрудника этой системы (AGENTS 4, п. 21)."""
        return self.acts_for_any_system or self.identity_system is system

    def may_read_alerts_of(self, system: IdentitySystem) -> bool:
        """Может ли автор читать алерты сотрудника этой системы (GET /employees/{id}/alerts, AGENTS 4, п. 21)."""
        return self.reads_all_employees or self.identity_system is system
