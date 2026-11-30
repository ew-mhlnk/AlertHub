"""Доменные ошибки модуля Alerts: недопустимые переходы и неверные шаблоны (AGENTS 7.3)."""


class InvalidAlertTransitionError(Exception):
    """Событие журнала не допускается диаграммой 4.6 из текущего статуса алерта."""


class InvalidReactionTransitionError(Exception):
    """Реакция не допускается диаграммой 4.7 и переходами AGENTS 4, п. 5 из текущего статуса получателя."""


class InvalidDedupTemplateError(Exception):
    """Шаблон dedup_key из справочника AlertType нельзя заполнить: нет подходящего варианта."""


class AlertAlreadyClosedError(Exception):
    """Алерт уже закрыт: реакции и ручное закрытие к нему не применяются."""


class NotRecipientError(Exception):
    """Реагирует не текущий получатель этого алерта (AGENTS 4, пп. 17, 21)."""


class ReassignTargetError(Exception):
    """Для reassigned не указан новый получатель, он неизвестен, неактивен или уже получатель алерта (FR-35)."""


class AlertNotFoundError(Exception):
    """Алерта, назначения или ссылки с таким id нет (или ссылка истекла и уже не показывается)."""


class ReactionLinkGoneError(Exception):
    """Ссылка реакции уже использована или истекла (FR-34): ответ 410."""


class IdentitySystemMismatchError(Exception):
    """Клиент API прислал сотрудника чужой системы (AGENTS 4, п. 21): ответ 403."""
