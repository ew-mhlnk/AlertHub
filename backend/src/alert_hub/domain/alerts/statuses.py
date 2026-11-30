"""Перечисления статусов алерта и получателя, реакций и политик (ТЗ 4.3, 4.6, 4.7; AGENTS 4, пп. 5, 7, 10)."""

from enum import StrEnum


class AlertStatus(StrEnum):
    """Статус алерта (диаграмма 4.6). Вычисляется из реакций и журнала, напрямую не выставляется."""

    CREATED = "created"
    NOTIFIED = "notified"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    AUTO_RESOLVED = "auto_resolved"


CLOSED_ALERT_STATUSES: frozenset[AlertStatus] = frozenset({AlertStatus.RESOLVED, AlertStatus.AUTO_RESOLVED})
"""Закрытые статусы: по ним частичный уникальный индекс dedup_key не действует (AGENTS 4, п. 1)."""


class Resolution(StrEnum):
    """Как закрыт алерт: политикой закрытия, авто-закрытием или вручную (AGENTS 4, п. 10)."""

    POLICY = "policy"
    AUTO = "auto"
    MANUAL = "manual"


class AssignmentStatus(StrEnum):
    """Статус получателя (диаграмма 4.7 + переходы из AGENTS 4, п. 5)."""

    PENDING = "pending"
    TIMED_OUT = "timed_out"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REASSIGNED = "reassigned"
    REJECTED = "rejected"


class Reaction(StrEnum):
    """Реакция сотрудника (FR-31, FR-43). help_requested не закрывает назначение, а сразу эскалирует."""

    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REASSIGNED = "reassigned"
    REJECTED = "rejected"
    HELP_REQUESTED = "help_requested"


class ReactionSource(StrEnum):
    """Откуда пришла реакция (FR-33): AlertAssignment.reacted_via."""

    API = "api"
    LINK = "link"
    TELEGRAM = "telegram"
    VIBER = "viber"
    TRUCKOFFICE = "truckoffice"
    CONSOLE = "console"


class ClosingPolicy(StrEnum):
    """Политика закрытия по типу алерта (FR-32)."""

    ALL_REQUIRED = "all_required"
    ANY = "any"


class LatePolicy(StrEnum):
    """Что делать с опоздавшим алертом, когда нарушение уже в прошлом (FR-13; AGENTS 4, п. 7)."""

    ESCALATE_NORMALLY = "escalate_normally"
    NOTIFY_WITHOUT_ESCALATION = "notify_without_escalation"
    AUTO_RESOLVE_WITH_REPORT = "auto_resolve_with_report"
