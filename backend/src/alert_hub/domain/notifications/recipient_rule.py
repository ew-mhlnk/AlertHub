"""Строка матрицы получателей «тип алерта × роль × уровень» из справочника recipient_rules (FR-30, FR-41)."""

from collections.abc import Sequence
from dataclasses import dataclass

from alert_hub.domain.models.enums import Channel, RecipientRole

TRIP_ROLES: frozenset[RecipientRole] = frozenset({RecipientRole.DRIVER, RecipientRole.MANAGER})
"""Роли, которые берутся из ответственных рейса TMS; остальные — из справочника role_assignments (AGENTS 4, п. 11)."""


@dataclass(frozen=True, slots=True)
class RecipientRule:
    """Кому и как сообщать об алерте типа на уровне level.

    sla_sec — за сколько получатель обязан отреагировать (FR-40); reaction_required — его реакция нужна
    для закрытия по политике all_required (FR-32). channels — каналы, по которым уведомление уходит сразу,
    fallback_channel — резервный канал, если основные не сработали (FR-51).
    """

    alert_type_code: str
    level: int
    role: RecipientRole
    sla_sec: int
    reaction_required: bool
    channels: tuple[Channel, ...]
    fallback_channel: Channel | None = None


def starting_rules(rules: Sequence[RecipientRule], notify_all_levels: bool) -> tuple[RecipientRule, ...]:
    """С каких строк матрицы начинается алерт: первый уровень или сразу все уровни (FR-41, FR-42)."""
    if notify_all_levels:
        return tuple(rules)
    return first_level_rules(rules)


def first_level_rules(rules: Sequence[RecipientRule]) -> tuple[RecipientRule, ...]:
    """Правила самого младшего уровня матрицы: с них начинается работа с алертом (FR-41: 0 мин — водитель).

    Следующие уровни подключает эскалация по истечении SLA (FR-40, этап 4).
    """
    if not rules:
        return ()
    first_level = min(rule.level for rule in rules)
    return tuple(rule for rule in rules if rule.level == first_level)
