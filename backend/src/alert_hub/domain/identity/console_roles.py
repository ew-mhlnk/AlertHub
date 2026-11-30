"""Роли пользователей консоли и их разбор из токена входа (AGENTS 1; 4, п. 21)."""

from enum import StrEnum


class ConsoleRole(StrEnum):
    """Роль пользователя консоли: viewer — просмотр, operator — реакции и эксплуатация,
    admin — справочники, клиенты API и webhooks, auditor — только чтение, включая историю и AuditLog."""

    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"
    AUDITOR = "auditor"


def roles_from_claim(raw_roles: object) -> frozenset[ConsoleRole]:
    """Известные роли из claim токена (список строк). Неизвестные значения отбрасываются.

    Ошибка формата не превращается в «нет доступа» молча: без ролей пользователь получит 403 с понятной причиной.
    """
    if not isinstance(raw_roles, list | tuple):
        return frozenset()
    known = {role.value: role for role in ConsoleRole}
    roles = set()
    for raw_role in raw_roles:
        if isinstance(raw_role, str) and raw_role in known:
            roles.add(known[raw_role])
    return frozenset(roles)
