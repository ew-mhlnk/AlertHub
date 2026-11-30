"""Доменные ошибки модуля Alerts: недопустимые переходы и неверные шаблоны (AGENTS 7.3)."""


class InvalidAlertTransitionError(Exception):
    """Событие журнала не допускается диаграммой 4.6 из текущего статуса алерта."""


class InvalidReactionTransitionError(Exception):
    """Реакция не допускается диаграммой 4.7 и переходами AGENTS 4, п. 5 из текущего статуса получателя."""


class InvalidDedupTemplateError(Exception):
    """Шаблон dedup_key из справочника AlertType нельзя заполнить: нет подходящего варианта."""
