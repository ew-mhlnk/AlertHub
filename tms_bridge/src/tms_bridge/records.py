"""Сотрудники и заказы вне рейсов: что изменилось с прошлой отправки и какое событие отправить (D-15, D-18)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from tms_bridge.events import BridgeEvent, EventHead, build_event, content_hash, next_version
from tms_bridge.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class RecordKind:
    """Вид записи: имя события, поле с номером и таблица памяти."""

    event: str
    id_field: str
    table: str


EMPLOYEES = RecordKind("employee.updated", "tms_employee_id", "published_employees")
ORDERS = RecordKind("order.updated", "tms_order_id", "published_orders")


@dataclass(frozen=True, slots=True)
class PublishedRecord:
    """Что о записи уже знает Alert Hub. Вместо снимка — отпечаток: в снимке есть личные данные.

    tracked = False — сотрудник уволен, заказ ушёл в рейс или отменён: искать его в каждой сверке не нужно.
    """

    record_id: str
    tracked: bool
    content_hash: str
    version: datetime


@dataclass(frozen=True, slots=True)
class CurrentRecord:
    """Запись, как она сейчас выглядит в TMS."""

    record_id: str
    tracked: bool
    snapshot: Snapshot


@dataclass(frozen=True, slots=True)
class RecordChange:
    """Событие и то, что нужно запомнить после его отправки."""

    event: BridgeEvent
    published: PublishedRecord


def changes_of(
    kind: RecordKind, known: Mapping[str, PublishedRecord], current: Iterable[CurrentRecord], read_at: datetime
) -> list[RecordChange]:
    """События только по тем записям, которые отличаются от отправленных."""
    changes = []
    for record in current:
        previous = known.get(record.record_id)
        fingerprint = content_hash(record.snapshot)
        if previous is not None and previous.content_hash == fingerprint:
            continue
        version = next_version(None if previous is None else previous.version, read_at)
        event = build_event(EventHead(kind.event, kind.id_field, record.record_id, version), record.snapshot)
        changes.append(RecordChange(event, PublishedRecord(record.record_id, record.tracked, fingerprint, version)))
    return changes
