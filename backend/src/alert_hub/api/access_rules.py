"""Кому разрешена каждая операция /api/v1: scope клиента API и роли консоли (ТЗ 7.1, 7.2; AGENTS 4, п. 21).

Это зеркало x-scope и x-console-roles из contracts/openapi.yaml; контрактный тест сверяет таблицу с контрактом,
поэтому разойтись они не могут. Операция без строки здесь не может быть защищена — require_access упадёт сразу.
"""

from dataclasses import dataclass

from alert_hub.domain.identity.console_roles import ConsoleRole

VIEWER, OPERATOR, ADMIN, AUDITOR = ConsoleRole.VIEWER, ConsoleRole.OPERATOR, ConsoleRole.ADMIN, ConsoleRole.AUDITOR
_EVERYONE = frozenset({VIEWER, OPERATOR, ADMIN, AUDITOR})


@dataclass(frozen=True, slots=True)
class Access:
    """scope — для клиента по ключу API; console_roles — для пользователя консоли (пусто — консоли нельзя)."""

    scope: str
    console_roles: frozenset[ConsoleRole] = frozenset()


ACCESS_RULES: dict[str, Access] = {
    "postEvent": Access("events:write"),
    "checkTrip": Access("checks:write"),
    "listAlerts": Access("alerts:read", _EVERYONE),
    "getAlert": Access("alerts:read", _EVERYONE),
    "getAlertTimeline": Access("alerts:read", _EVERYONE),
    "postAlertReaction": Access("reactions:write", frozenset({OPERATOR})),
    "closeAlertManually": Access("alerts:close", frozenset({OPERATOR})),
    "resendAssignmentNotification": Access("ops:manage", frozenset({OPERATOR})),
    "listEmployeeAlerts": Access("alerts:read", _EVERYONE),
    "setUnitMaintenance": Access("units:manage", frozenset({OPERATOR})),
    "listWebhookSubscriptions": Access("webhooks:manage", frozenset({ADMIN})),
    "createWebhookSubscription": Access("webhooks:manage", frozenset({ADMIN})),
    "deleteWebhookSubscription": Access("webhooks:manage", frozenset({ADMIN})),
    "listDirectories": Access("directories:manage", frozenset({ADMIN, AUDITOR})),
    "getDirectory": Access("directories:manage", frozenset({ADMIN, AUDITOR})),
    "replaceDirectory": Access("directories:manage", frozenset({ADMIN})),
    "listApiClients": Access("api_clients:manage", frozenset({ADMIN, AUDITOR})),
    "createApiClient": Access("api_clients:manage", frozenset({ADMIN})),
    "deactivateApiClient": Access("api_clients:manage", frozenset({ADMIN})),
    "listDlqMessages": Access("ops:manage", frozenset({OPERATOR, AUDITOR})),
    "replayDlqMessage": Access("ops:manage", frozenset({OPERATOR})),
    "discardDlqMessage": Access("ops:manage", frozenset({OPERATOR})),
}
