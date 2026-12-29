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
    "getAlertEvidence": Access("alerts:read", _EVERYONE),
    "getAlertTimeline": Access("alerts:read", _EVERYONE),
    "postAlertReaction": Access("reactions:write", frozenset({OPERATOR})),
    "closeAlertManually": Access("alerts:close", frozenset({OPERATOR})),
    "resendAssignmentNotification": Access("ops:manage", frozenset({OPERATOR})),
    "listEmployeeAlerts": Access("alerts:read:own", _EVERYONE),
    "getEmployeeAlertSummary": Access("alerts:read:own", _EVERYONE),
    "getEmployeeAlert": Access("alerts:read:own", _EVERYONE),
    "markEmployeeAlertOpened": Access("reactions:write", frozenset({OPERATOR})),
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
    "listDocumentTypes": Access("directories:manage", frozenset({ADMIN, AUDITOR})),
    # Консоль администрирования. console:* — права только для консоли: клиенту API их не выдать.
    "getConsoleProfile": Access("console:profile", _EVERYONE),
    "listConsoleUsers": Access("console_users:manage", frozenset({ADMIN, AUDITOR})),
    "setConsoleUserRoles": Access("console_users:manage", frozenset({ADMIN})),
    "listEmployees": Access("directories:manage", frozenset({ADMIN, AUDITOR, OPERATOR})),
    "listPositions": Access("directories:manage", frozenset({ADMIN, AUDITOR})),
    "setEmployeeNotifications": Access("directories:manage", frozenset({ADMIN})),
    "linkEmployeeIdentity": Access("directories:manage", frozenset({ADMIN})),
    "unlinkEmployeeIdentity": Access("directories:manage", frozenset({ADMIN})),
    "createMessengerLink": Access("directories:manage", frozenset({ADMIN})),
    "listChannels": Access("ops:manage", frozenset({ADMIN, AUDITOR, OPERATOR})),
    "sendTestNotification": Access("ops:manage", frozenset({ADMIN, OPERATOR})),
    "listWebhookDeliveries": Access("webhooks:manage", frozenset({ADMIN})),
    "testWebhookSubscription": Access("webhooks:manage", frozenset({ADMIN})),
}
