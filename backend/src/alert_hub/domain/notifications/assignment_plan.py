"""План назначений: правило матрицы × сотрудники роли → одно назначение на сотрудника (FR-30, FR-31)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule


@dataclass(frozen=True, slots=True)
class PlannedAssignment:
    """Будущий AlertAssignment. Каналы и SLA копируются из справочника на момент создания (AGENTS 4, п. 22)."""

    employee_id: UUID
    role: RecipientRole
    level: int
    required: bool
    sla_sec: int
    channels: tuple[Channel, ...]
    fallback_channel: Channel | None


def plan_assignments(
    rules: Sequence[RecipientRule], members: Mapping[RecipientRole, Sequence[UUID]]
) -> tuple[PlannedAssignment, ...]:
    """Назначения по правилам одного уровня. Порядок — как у правил, затем как у сотрудников роли.

    Если сотрудник попал в несколько ролей (например, водитель и он же менеджер), он получает одно
    назначение: обязательное, если обязательна хоть одна роль, с самым коротким SLA и всеми каналами.
    """
    planned: dict[UUID, PlannedAssignment] = {}
    for rule in rules:
        for employee_id in members.get(rule.role, ()):
            candidate = _from_rule(rule, employee_id)
            existing = planned.get(employee_id)
            planned[employee_id] = candidate if existing is None else _merge(existing, candidate)
    return tuple(planned.values())


def _from_rule(rule: RecipientRule, employee_id: UUID) -> PlannedAssignment:
    return PlannedAssignment(
        employee_id=employee_id,
        role=rule.role,
        level=rule.level,
        required=rule.reaction_required,
        sla_sec=rule.sla_sec,
        channels=rule.channels,
        fallback_channel=rule.fallback_channel,
    )


def _merge(first: PlannedAssignment, second: PlannedAssignment) -> PlannedAssignment:
    channels = first.channels + tuple(channel for channel in second.channels if channel not in first.channels)
    fallback = first.fallback_channel if first.fallback_channel is not None else second.fallback_channel
    if fallback in channels:
        # Резервный канал, который и так основной, ничего не даёт: при его сбое резерв тоже не сработает.
        fallback = None
    return PlannedAssignment(
        employee_id=first.employee_id,
        role=first.role,
        level=min(first.level, second.level),
        required=first.required or second.required,
        sla_sec=min(first.sla_sec, second.sla_sec),
        channels=channels,
        fallback_channel=fallback,
    )
