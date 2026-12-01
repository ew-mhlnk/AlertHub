"""Доступ к консоли: кто может входить и с какими ролями. Роли выдаёт и забирает администратор в консоли.

Пользователь появляется в списке после первого входа (с ролями из SSO). Снять роль администратора
с последнего администратора нельзя: иначе в консоли некому будет выдавать роли.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.console_admin import ConsoleUnitOfWorkFactory, ConsoleUserRecord, LastAdminError
from alert_hub.domain.identity.console_roles import ConsoleRole
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


class ListConsoleUsers:
    """Все пользователи консоли."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self) -> Sequence[ConsoleUserRecord]:
        """Пользователи по имени."""
        async with self._unit_of_work() as store:
            return await store.console_users.list_users()


@dataclass(frozen=True, slots=True)
class RoleChange:
    """Новые роли пользователя (пусто — доступа нет), имя для списка и причина."""

    subject: str
    display_name: str | None
    roles: frozenset[ConsoleRole]
    reason: str


class SetConsoleUserRoles:
    """Выдаёт или забирает роли; пустой набор — доступа нет."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, change: RoleChange, actor: Actor) -> ConsoleUserRecord:
        """Ошибка: LastAdminError (409)."""
        subject, roles = change.subject, change.roles
        async with self._unit_of_work() as store:
            admins = set(await store.console_users.subjects_with_role(ConsoleRole.ADMIN))
            if ConsoleRole.ADMIN not in roles and admins == {subject}:
                raise LastAdminError("Это последний администратор: сначала выдайте роль администратора кому-то ещё")
            updated_by = f"{actor.type.value}:{actor.id}"
            user = await store.console_users.set_roles(subject, change.display_name, roles, updated_by)
            details = (("roles", ",".join(sorted(role.value for role in roles)) or "—"),)
            record = AuditRecord(actor, "console_user.roles_changed", "console_user", subject, change.reason, details)
            await store.audit.append(record)
            await store.commit()
        logger.info("console_user_roles_changed", subject=subject, roles=len(roles))
        return user
