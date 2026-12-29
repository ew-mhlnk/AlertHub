"""PostgreSQL: пользователи консоли и их роли, выданные в консоли; сводки журнала доставки для консоли."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from alert_hub.adapters.db.sorted_pages import ListSpec, by_number, by_text, by_time, list_queries, read_page
from alert_hub.application.ports.console_admin import (
    ChannelStats,
    ConsoleUserRecord,
    WebhookDeliveryRecord,
    WebhookDeliverySort,
)
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.identity.console_roles import ConsoleRole
from alert_hub.domain.models.enums import Channel

_COLUMNS = "subject, display_name, roles, last_seen_at, updated_by, roles_updated_at"
_LIST = text(f"SELECT {_COLUMNS} FROM console_users ORDER BY COALESCE(display_name, subject), subject")
_GET = text(f"SELECT {_COLUMNS} FROM console_users WHERE subject = :subject")
_SET = text(
    "INSERT INTO console_users (subject, display_name, roles, updated_by, roles_updated_at) "
    "VALUES (:subject, :display_name, :roles, :updated_by, now()) ON CONFLICT (subject) DO UPDATE SET "
    "display_name = COALESCE(EXCLUDED.display_name, console_users.display_name), roles = EXCLUDED.roles, "
    f"updated_by = EXCLUDED.updated_by, roles_updated_at = now() RETURNING {_COLUMNS}"
)
_WITH_ROLE = text("SELECT subject FROM console_users WHERE :role = ANY(roles)")
# Первый вход: пользователь заводится с ролями из токена; дальше действуют роли, выданные в консоли.
# Отметка «был в консоли» обновляется не чаще раза в 5 минут, чтобы не писать в БД на каждый запрос.
_ROLES = text(
    "SELECT roles, last_seen_at < now() - interval '5 minutes' AS stale FROM console_users WHERE subject = :subject"
)
_REGISTER = text(
    "INSERT INTO console_users (subject, display_name, roles, last_seen_at) VALUES (:subject, :display_name, "
    ":roles, now()) ON CONFLICT (subject) DO NOTHING"
)
_TOUCH = text(
    "UPDATE console_users SET last_seen_at = now(), display_name = COALESCE(:display_name, display_name) "
    "WHERE subject = :subject"
)
_CHANNEL_STATS = text(
    "SELECT channel, count(*) FILTER (WHERE status = 'delivered') AS delivered, "
    "count(*) FILTER (WHERE status IN ('temporary_failure', 'permanent_failure')) AS failed, "
    "(array_agg(error ORDER BY created_at DESC) FILTER (WHERE error IS NOT NULL))[1] AS last_error, "
    "max(created_at) FILTER (WHERE error IS NOT NULL) AS last_error_at "
    "FROM deliveries WHERE created_at >= :since GROUP BY channel"
)
# Отправки webhooks — задачи scheduled_jobs (scope webhook_delivery): статус, число попыток и последняя ошибка.
_EVENT_TYPE = "CAST(arguments->>'body' AS jsonb)->>'event_type'"
_WEBHOOK_DELIVERIES = list_queries(
    ListSpec(
        columns=f"id, attempt, status, last_error, created_at, updated_at, {_EVENT_TYPE} AS event_type",
        source="FROM scheduled_jobs WHERE kind = 'send_webhook' AND arguments->>'scope' = 'webhook_delivery' "
        "AND arguments->>'subscription_id' = :subscription_id",
        time="created_at",
        sorts={
            WebhookDeliverySort.CREATED_AT: by_time("created_at"),
            WebhookDeliverySort.EVENT_TYPE: by_text(_EVENT_TYPE),
            WebhookDeliverySort.ATTEMPTS: by_number("attempt"),
            WebhookDeliverySort.STATUS: by_text("status"),
        },
    )
)


class SqlConsoleUsers:
    """Реализация ConsoleUserAdmin."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def list_users(self) -> Sequence[ConsoleUserRecord]:
        """Все пользователи по имени."""
        return [_user(row) for row in (await self._connection.execute(_LIST)).all()]

    async def get(self, subject: str) -> ConsoleUserRecord | None:
        """Пользователь или None."""
        row = (await self._connection.execute(_GET, {"subject": subject})).first()
        return None if row is None else _user(row)

    async def set_roles(
        self, subject: str, display_name: str | None, roles: frozenset[ConsoleRole], updated_by: str
    ) -> ConsoleUserRecord:
        """Задаёт роли."""
        values = {"subject": subject, "display_name": display_name, "roles": _sorted(roles), "updated_by": updated_by}
        return _user((await self._connection.execute(_SET, values)).one())

    async def subjects_with_role(self, role: ConsoleRole) -> Sequence[str]:
        """У кого есть роль."""
        return [row.subject for row in (await self._connection.execute(_WITH_ROLE, {"role": role.value})).all()]


class SqlConsoleAccess:
    """Реализация ConsoleAccess на своём соединении (вызывается при каждом запросе консоли)."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def effective_roles(
        self, subject: str, display_name: str | None, token_roles: frozenset[ConsoleRole]
    ) -> frozenset[ConsoleRole]:
        """Роли из console_users; при первом входе туда записываются роли из токена."""
        values = {"subject": subject, "display_name": display_name, "roles": _sorted(token_roles)}
        async with self._engine.begin() as connection:
            row = (await connection.execute(_ROLES, values)).first()
            if row is None:
                await connection.execute(_REGISTER, values)
                row = (await connection.execute(_ROLES, values)).one()
            elif row.stale is not False:
                await connection.execute(_TOUCH, values)
        return frozenset(ConsoleRole(role) for role in row.roles)


class SqlDeliveryReports:
    """Реализация DeliveryReports."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def channel_stats(self, since: datetime) -> Sequence[ChannelStats]:
        """Статистика по каналам."""
        rows = (await self._connection.execute(_CHANNEL_STATS, {"since": since})).all()
        return [ChannelStats(Channel(row.channel), row.delivered, row.failed, row.last_error, row.last_error_at)
                for row in rows]  # fmt: skip

    async def webhook_deliveries(self, subscription_id: UUID, page: PageRequest) -> Page[WebhookDeliveryRecord]:
        """Попытки по подписке."""
        values = {"subscription_id": str(subscription_id)}
        rows, next_cursor = await read_page(self._connection, _WEBHOOK_DELIVERIES, values, page)
        items = [WebhookDeliveryRecord(row.id, row.event_type, row.attempt, row.status, row.last_error, row.created_at,
                                       row.updated_at) for row in rows]  # fmt: skip
        return Page(items, next_cursor)


def _sorted(roles: frozenset[ConsoleRole]) -> list[str]:
    return sorted(role.value for role in roles)


def _user(row: Row[Any]) -> ConsoleUserRecord:
    roles = frozenset(ConsoleRole(role) for role in row.roles)
    return ConsoleUserRecord(row.subject, row.display_name, roles, row.last_seen_at, row.updated_by,
                             row.roles_updated_at)  # fmt: skip
