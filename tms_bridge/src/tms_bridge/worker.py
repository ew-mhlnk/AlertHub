"""Рабочий цикл: аудит каждые несколько секунд, полная сверка раз в минуту, одна ведущая копия (ТЗ 5.10; D-12)."""

import asyncio
import time
from dataclasses import dataclass

import structlog

from tms_bridge.broker import RabbitPublisher
from tms_bridge.debouncer import Debouncer
from tms_bridge.ports import AuditRecord, TmsSource
from tms_bridge.settings import Settings
from tms_bridge.state_store import leadership
from tms_bridge.status import BridgeStatus, Role
from tms_bridge.sync_records import SyncEmployees, SyncOrders
from tms_bridge.sync_trips import SyncRules, SyncTrips

logger = structlog.get_logger(__name__)

RETRY_MIN_SEC = 1.0
RETRY_MAX_SEC = 30.0
STANDBY_CHECK_SEC = 5.0


class BridgeWorker:
    """Держит цикл живым: сбой Oracle, брокера или PostgreSQL — пауза и новая попытка с полной сверки.

    Полная сверка при каждом старте находит всё, что изменилось за время простоя.
    """

    def __init__(self, settings: Settings, source: TmsSource, status: BridgeStatus) -> None:
        self._settings = settings
        self._source = source
        self._status = status

    async def run(self) -> None:
        """Работает до отмены задачи."""
        delay = RETRY_MIN_SEC
        while True:
            started = time.monotonic()
            try:
                await self._run_once()
                continue
            except Exception as error:
                # Граница процесса: любой сбой пишем в лог и повторяем, иначе мост молча остановится.
                self._status.failed()
                logger.error("bridge_cycle_failed", error=type(error).__name__, reason=str(error)[:300])
            delay = RETRY_MIN_SEC if time.monotonic() - started > RETRY_MAX_SEC else min(delay * 2, RETRY_MAX_SEC)
            await asyncio.sleep(delay)

    async def _run_once(self) -> None:
        async with leadership(self._settings.state_database_url) as memory:
            if memory is None:
                self._status.role = Role.STANDBY
                await asyncio.sleep(STANDBY_CHECK_SEC)
                return
            async with RabbitPublisher(self._settings.rabbitmq_url) as publisher:
                self._status.role = Role.LEADER
                logger.info("bridge_leader_started")
                rules = SyncRules(self._settings.tms_zone, self._settings.sync.trip_max_age_days)
                syncs = Syncs(
                    SyncTrips(self._source, publisher, memory.trips, rules),
                    SyncOrders(self._source, publisher, memory.orders, rules),
                    SyncEmployees(self._source, publisher, memory.employees),
                )
                await TmsWatcher(self._settings, self._source, syncs).run(self._status)


@dataclass(frozen=True, slots=True)
class Syncs:
    """Что сверяет ведущая копия."""

    trips: SyncTrips
    orders: SyncOrders
    employees: SyncEmployees


class TmsWatcher:
    """Цикл ведущей копии: какие рейсы изменились и когда всё перечитать."""

    def __init__(self, settings: Settings, source: TmsSource, syncs: Syncs) -> None:
        self._settings = settings.sync
        self._source = source
        self._syncs = syncs
        self._debouncer = Debouncer(self._settings.quiet_sec, self._settings.max_wait_sec)
        self._seen: set[AuditRecord] = set()

    async def run(self, status: BridgeStatus) -> None:
        """Работает до первого сбоя: его обработает BridgeWorker."""
        next_full_sync = next_employee_sync = time.monotonic()
        while True:
            now = time.monotonic()
            await self._read_audit(now)
            await self._syncs.trips.sync_changed(self._debouncer.take_due(now))
            if now >= next_employee_sync:
                # Раньше рейсов и заказов: их менеджер и водитель уже будут известны вместе с должностью.
                await self._syncs.employees.sync_all()
                next_employee_sync = now + self._settings.employee_sync_sec
            if now >= next_full_sync:
                await self._syncs.trips.sync_all(self._debouncer.waiting())
                await self._syncs.orders.sync_all()
                next_full_sync = now + self._settings.full_sync_sec
                status.synced()
            await asyncio.sleep(self._settings.poll_sec)

    async def _read_audit(self, now: float) -> None:
        # Окно перекрывается с прошлым: запись с поздним коммитом видна не сразу. Уже виденные не считаем.
        records = set(await self._source.recent_changes(self._settings.audit_window_sec))
        for record in records - self._seen:
            self._debouncer.touch(record.trip_id, now)
        self._seen = records
