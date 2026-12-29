"""PostgreSQL: журнал доставки deliveries — только добавление (FR-52; AGENTS 3, п. 12; 4, пп. 23, 26)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.notifications import DeliveryRecord
from alert_hub.domain.models.enums import Channel

_APPEND = text(
    "INSERT INTO deliveries (id, assignment_id, channel, attempt, status, address_masked, error, sent_at, "
    "is_fallback) VALUES (gen_random_uuid(), :assignment_id, :channel, :attempt, :status, :address_masked, "
    ":error, :sent_at, :is_fallback)"
)
_HAS_DELIVERED = text(
    "SELECT EXISTS (SELECT 1 FROM deliveries WHERE assignment_id = :assignment_id AND status = 'delivered' "
    "AND (CAST(:count_cabinet AS boolean) OR channel <> 'cabinet'))"
)
_DELIVERED_SINCE = text(
    "SELECT count(*) FROM deliveries d JOIN alert_assignments a ON a.id = d.assignment_id "
    "WHERE a.employee_id = :employee_id AND d.status = 'delivered' AND d.created_at >= :since "
    "AND d.channel <> 'cabinet'"  # кабинет не отвлекает, шторм уведомлений он не создаёт (D-17)
)
# Отложенные в сводку: есть строка digested по каналу, и после неё по этому каналу ничего не было.
_AWAITING_DIGEST = text(
    "SELECT d.assignment_id FROM deliveries d JOIN alert_assignments a ON a.id = d.assignment_id "
    "WHERE a.employee_id = :employee_id AND d.channel = :channel AND d.status = 'digested' "
    "AND a.status NOT IN ('resolved', 'reassigned', 'rejected') "
    "AND EXISTS (SELECT 1 FROM alerts al WHERE al.id = a.alert_id AND al.status NOT IN ('resolved', 'auto_resolved')) "
    "AND NOT EXISTS (SELECT 1 FROM deliveries later WHERE later.assignment_id = d.assignment_id "
    "  AND later.channel = d.channel AND later.status <> 'digested' AND later.created_at >= d.created_at) "
    "GROUP BY d.assignment_id ORDER BY min(d.created_at)"
)


class SqlDeliveries:
    """Реализация DeliveryJournal. Методов изменения нет: права БД и триггер запрещают UPDATE/DELETE."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def append(self, record: DeliveryRecord) -> None:
        """Добавляет попытку. Адрес — только маскированный, текст не хранится."""
        await self._connection.execute(
            _APPEND,
            {
                "assignment_id": record.assignment_id,
                "channel": record.channel.value,
                "attempt": record.attempt,
                "status": record.status.value,
                "address_masked": record.address_masked,
                "error": record.error,
                "sent_at": record.sent_at,
                "is_fallback": record.is_fallback,
            },
        )

    async def has_delivered(self, assignment_id: UUID, count_cabinet: bool = True) -> bool:
        """Дошло ли хоть одно уведомление по назначению."""
        parameters = {"assignment_id": assignment_id, "count_cabinet": count_cabinet}
        return bool((await self._connection.execute(_HAS_DELIVERED, parameters)).scalar_one())

    async def delivered_to_employee_since(self, employee_id: UUID, since: datetime) -> int:
        """Сколько уведомлений сотрудник получил с момента since."""
        parameters = {"employee_id": employee_id, "since": since}
        return int((await self._connection.execute(_DELIVERED_SINCE, parameters)).scalar_one())

    async def awaiting_digest(self, employee_id: UUID, channel: Channel) -> Sequence[UUID]:
        """Назначения, ждущие сводки по каналу, в порядке откладывания."""
        rows = await self._connection.execute(_AWAITING_DIGEST, {"employee_id": employee_id, "channel": channel.value})
        return [row.assignment_id for row in rows]
