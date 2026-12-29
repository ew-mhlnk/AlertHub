"""Сверка сотрудников и заказов вне рейсов: у них нет аудита, поэтому список перечитывается целиком (D-15, D-18)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from tms_bridge.mass_loss import is_mass_loss
from tms_bridge.ports import EventPublisher, PublishedRecords, TmsSource
from tms_bridge.records import EMPLOYEES, ORDERS, CurrentRecord, RecordKind, changes_of
from tms_bridge.snapshot import employee_snapshot, order_snapshot
from tms_bridge.sync_trips import SyncRules
from tms_bridge.tms_rows import Row

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RecordSender:
    """Отправляет изменившиеся записи одного вида. Состояние пишется после подтверждения брокера, как у рейсов."""

    kind: RecordKind
    publisher: EventPublisher
    published: PublishedRecords

    async def send(self, current: Sequence[CurrentRecord], read_at: datetime) -> int:
        """Возвращает число отправленных событий."""
        known = await self.published.get(record.record_id for record in current)
        changes = changes_of(self.kind, known, current, read_at)
        for change in changes:
            await self.publisher.publish(change.event)
            await self.published.save(change.published)
        if changes:
            logger.info("records_published", record_event=self.kind.event, count=len(changes))
        return len(changes)

    async def without_mass_loss(self, lost: Iterable[str]) -> list[str]:
        """Разом пропала половина записей — похоже на сбой view или прав: такие записи не трогаем."""
        ids = sorted(lost)
        known = len(await self.published.tracked_ids())
        if not is_mass_loss(len(ids), known):
            return ids
        logger.error("mass_disappearance_blocked", record_event=self.kind.event, lost=len(ids), known=known)
        return []


class SyncEmployees:
    """Все работающие сотрудники TMS, а не только участники рейсов. Кто пропал из списка, тот уволен."""

    def __init__(self, source: TmsSource, publisher: EventPublisher, published: PublishedRecords) -> None:
        self._source = source
        self._sender = RecordSender(EMPLOYEES, publisher, published)

    async def sync_all(self) -> int:
        """Полная сверка. Возвращает число отправленных событий."""
        read = await self._source.all_employees()
        working = [CurrentRecord(str(int(row["EMPLOYEE_ID"])), True, employee_snapshot(row)) for row in read.rows]
        tracked = await self._sender.published.tracked_ids()
        lost = await self._sender.without_mass_loss(tracked - {record.record_id for record in working})
        dismissed = [CurrentRecord(employee_id, False, {"active": False}) for employee_id in lost]
        return await self._sender.send([*working, *dismissed], read.read_at)


class SyncOrders:
    """Заказы, которые ждут рейса: менеджер узнаёт о пустых полях сразу, а не когда машина уже выехала."""

    def __init__(
        self, source: TmsSource, publisher: EventPublisher, published: PublishedRecords, rules: SyncRules
    ) -> None:
        self._source = source
        self._sender = RecordSender(ORDERS, publisher, published)
        self._rules = rules

    async def sync_all(self) -> int:
        """Полная сверка. Возвращает число отправленных событий."""
        read = await self._source.waiting_orders(self._rules.trip_max_age_days)
        waiting = await self._waiting(read.rows)
        lost = await self._sender.published.tracked_ids() - {record.record_id for record in waiting}
        return await self._sender.send([*waiting, *await self._finished(lost, read.read_at)], read.read_at)

    async def _waiting(self, rows: Sequence[Row]) -> list[CurrentRecord]:
        managers = await self._source.employees({int(row["MANAGER_ID"]) for row in rows if row["MANAGER_ID"]})
        return [
            CurrentRecord(
                _order_id(row),
                True,
                order_snapshot(row, managers.get(int(row["MANAGER_ID"] or 0)), self._rules.zone),
            )
            for row in rows
        ]

    async def _finished(self, order_ids: Iterable[str], read_at: datetime) -> list[CurrentRecord]:
        ids = frozenset(order_ids)
        if not ids:
            return []
        rows = {_order_id(row): row for row in (await self._source.orders_by_ids(ids)).rows}
        deleted = await self._sender.without_mass_loss(ids - rows.keys())
        ended = {order_id: _state(row) for order_id, row in rows.items() if not self._still_waits(row, read_at)}
        if len(ended) < len(rows):
            logger.error("waiting_orders_incomplete", missing=len(rows) - len(ended))
        states = ended | dict.fromkeys(deleted, "gone")
        return [CurrentRecord(order_id, False, {"state": state}) for order_id, state in states.items()]

    def _still_waits(self, row: Row, read_at: datetime) -> bool:
        # Сам заказ говорит, что ждёт рейса, а в списке ждущих его нет: неполон список. Просьбы по нему не закрываем.
        if row["STARTED"] or row["IS_CANCELLED"] or row["ORDER_CREATED"] is None:
            return False
        created_at = row["ORDER_CREATED"].replace(tzinfo=self._rules.zone)
        return bool(read_at - created_at < timedelta(days=self._rules.trip_max_age_days))


def _order_id(row: Row) -> str:
    return str(int(row["ORDER_ID"]))


def _state(row: Row) -> str:
    # Ни в рейсе, ни отменён — значит, заказ старше срока наблюдения: просьбы по нему тоже пора закрыть.
    return "in_trip" if row["STARTED"] and not row["IS_CANCELLED"] else "gone"
