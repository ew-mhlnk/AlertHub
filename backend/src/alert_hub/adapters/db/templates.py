"""PostgreSQL: шаблоны уведомлений notification_templates (FR-53, FR-11)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose

DEFAULT_LOCALE = "ru"
# Шаблон типа алерта важнее общего шаблона канала (alert_type_code IS NULL): NULLS LAST.
_FIND = text(
    "SELECT subject, body FROM notification_templates WHERE purpose = :purpose AND channel = :channel "
    "AND locale = :locale AND (alert_type_code = :code OR alert_type_code IS NULL) "
    "ORDER BY alert_type_code NULLS LAST LIMIT 1"
)


class SqlTemplates:
    """Реализация TemplateCatalog."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find(
        self, alert_type_code: str | None, purpose: TemplatePurpose, channel: Channel
    ) -> MessageTemplate | None:
        """Шаблон типа, а если его нет — общий шаблон канала."""
        parameters = {
            "purpose": purpose.value,
            "channel": channel.value,
            "locale": DEFAULT_LOCALE,
            "code": alert_type_code,
        }
        row = (await self._connection.execute(_FIND, parameters)).first()
        return None if row is None else MessageTemplate(subject=row.subject, body=row.body)
