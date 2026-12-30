"""Порт отложенных задач в PostgreSQL: таймеры эскалации, отправки, дозапросы (NFR-4, NFR-5; AGENTS 3, п. 5)."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.unit_of_work import UnitOfWork


class JobKind(StrEnum):
    """Виды задач в таблице scheduled_jobs."""

    ESCALATION = "escalation"
    SEND_NOTIFICATION = "send_notification"
    SEND_WEBHOOK = "send_webhook"
    GAP_RECOVERY = "gap_recovery"
    RECONCILE = "reconcile"
    DOCUMENTS_DAILY_CHECK = "documents_daily_check"
    DOCUMENTS_CHECK = "documents_check"
    MAINTENANCE_EXPIRY = "maintenance_expiry"
    RETENTION = "retention"
    LAST_SEEN_FLUSH = "last_seen_flush"
    LIVENESS_CHECK = "liveness_check"


@dataclass(frozen=True, slots=True)
class NewJob:
    """Задача, которую нужно выполнить не раньше run_at.

    dedup_key не даёт поставить одну и ту же задачу дважды (например, эскалацию одного назначения).
    """

    kind: JobKind
    run_at: datetime
    arguments: Mapping[str, str] = field(default_factory=dict)
    dedup_key: str | None = None


@dataclass(frozen=True, slots=True)
class ClaimedJob:
    """Задача, взятая воркером в работу через SELECT ... FOR UPDATE SKIP LOCKED."""

    id: UUID
    kind: JobKind
    run_at: datetime
    attempt: int
    max_attempts: int
    arguments: Mapping[str, str]


class ScheduledJobQueue(Protocol):
    """Очередь задач в БД. Две реплики воркера никогда не берут одну задачу (NFR-4)."""

    async def schedule(self, job: NewJob) -> bool:
        """Ставит задачу в текущей транзакции. False — активная задача с тем же dedup_key уже есть."""
        ...

    async def claim_due(
        self, kinds: Sequence[JobKind], limit: int, partition: Mapping[str, str] | None = None
    ) -> Sequence[ClaimedJob]:
        """Берёт в работу задачи, у которых наступил run_at.

        partition — только задачи с этими значениями аргументов (например, channel = mail): у каждого канала
        своя очередь, и медленная почта не задерживает Telegram (FR-50).
        """
        ...

    async def complete(self, job_id: UUID) -> None:
        """Отмечает задачу выполненной."""
        ...

    async def retry_later(self, job_id: UUID, run_at: datetime, error: str) -> None:
        """Возвращает задачу в очередь на новое время после временного сбоя."""
        ...

    async def requeue_interrupted(self, job_id: UUID, run_at: datetime, error: str) -> None:
        """Возвращает в очередь свою задачу, итог которой не записан из-за сбоя БД.

        Если итог всё-таки записан или задачу уже взял другой воркер, ничего не меняет.
        """
        ...

    async def fail(self, job_id: UUID, error: str) -> None:
        """Отмечает задачу проваленной после исчерпания попыток (её разбирают люди)."""
        ...

    async def cancel(self, dedup_key: str) -> None:
        """Отменяет ещё не выполненную задачу (например, эскалацию после реакции, FR-44)."""
        ...


class JobsUnitOfWork(UnitOfWork, Protocol):
    """Транзакция, в которой доступна очередь задач: этого хватает исполнителю задач."""

    @property
    def jobs(self) -> ScheduledJobQueue:
        """Отложенные задачи."""
        ...


JobsUnitOfWorkFactory = Callable[[], JobsUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""
