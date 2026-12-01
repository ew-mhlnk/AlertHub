"""Привязка Telegram по ссылке: администратор получает ссылку t.me/<бот>?start=<код>, сотрудник открывает её,
бот получает «/start <код>», и chat_id сотрудника привязывается к его карточке (ТЗ 5.9).

Код одноразовый, живёт сутки, в БД только его хэш (AGENTS 3, п. 8). Без имени бота привязка по ссылке выключена.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.console_admin import (
    ConsoleUnitOfWorkFactory,
    EmployeeNotFoundError,
    MessengerLinkUnavailableError,
)
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.domain.journal.timeline import SYSTEM_ACTOR, Actor
from alert_hub.domain.models.enums import IdentitySystem

logger = structlog.get_logger(__name__)

LINK_LIFETIME = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class MessengerLink:
    """Ссылка для сотрудника и до какого момента она действует."""

    url: str
    expires_at: datetime


class CreateMessengerLink:
    """Выдаёт одноразовую ссылку привязки Telegram для сотрудника."""

    def __init__(
        self, unit_of_work: ConsoleUnitOfWorkFactory, tokens: TokenHasher, clock: Clock, bot_username: str | None
    ) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens
        self._clock = clock
        self._bot_username = bot_username

    async def execute(self, employee_id: UUID, actor: Actor) -> MessengerLink:
        """Ошибки: MessengerLinkUnavailableError (409), EmployeeNotFoundError (404)."""
        if not self._bot_username:
            raise MessengerLinkUnavailableError("Не задано имя Telegram-бота (ALERTHUB_TELEGRAM_BOT_USERNAME)")
        issued = self._tokens.issue()
        expires_at = self._clock.now() + LINK_LIFETIME
        async with self._unit_of_work() as store:
            if await store.employee_admin.get(employee_id) is None:
                raise EmployeeNotFoundError("Сотрудник не найден")
            await store.link_codes.add(issued.token_hash, employee_id, IdentitySystem.TELEGRAM, expires_at)
            await store.audit.append(AuditRecord(actor, "employee.link_issued", "employee", str(employee_id),
                                                 details=(("system", "telegram"),)))  # fmt: skip
            await store.commit()
        return MessengerLink(f"https://t.me/{self._bot_username.lstrip('@')}?start={issued.token}", expires_at)


class ConsumeMessengerLink:
    """«/start <код>» от бота: привязывает chat_id к сотруднику, если код действует и chat_id свободен."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory, tokens: TokenHasher, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens
        self._clock = clock

    async def execute(self, code: str, chat_id: str) -> str:
        """Текст ответа сотруднику в чате."""
        async with self._unit_of_work() as store:
            employee_id = await store.link_codes.consume(self._tokens.hash(code), IdentitySystem.TELEGRAM,
                                                         self._clock.now())  # fmt: skip
            if employee_id is None:
                return "Ссылка устарела или уже использована. Попросите администратора прислать новую."
            owner = await store.employee_admin.link_identity(employee_id, IdentitySystem.TELEGRAM, chat_id)
            if owner != employee_id:
                return "Этот Telegram уже привязан к другому сотруднику. Обратитесь к администратору."
            await store.audit.append(AuditRecord(SYSTEM_ACTOR, "employee.identity_linked", "employee",
                                                 str(employee_id), details=(("system", "telegram"),)))  # fmt: skip
            await store.commit()
        logger.info("telegram_linked", employee_id=str(employee_id))
        return "Готово! Уведомления Alert Hub будут приходить сюда."
