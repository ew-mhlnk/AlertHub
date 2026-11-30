"""Задачи отправки уведомлений в scheduled_jobs: аргументы, ключи дедупликации, отмена (AGENTS 3, пп. 5, 10; FR-51).

Уведомление не отправляется из транзакции алерта: в ней только ставится задача, а отправляет её воркер.
Одна активная задача на пару «назначение × канал» — повторы и резервный канал не дублируют отправку.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob, ScheduledJobQueue
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.template import TemplatePurpose

DIGEST_SCOPE = "digest"
"""Значение аргумента scope у задачи сводки (AGENTS 4, п. 26): её выполняет отдельный обработчик."""


def notification_dedup_key(
    assignment_id: UUID, channel: Channel, purpose: TemplatePurpose = TemplatePurpose.ALERT
) -> str:
    """Ключ задачи отправки назначению по каналу. Тихое письмо (FR-44) — своя задача, не повтор уведомления."""
    if purpose is TemplatePurpose.SILENT_RESOLVE:
        return f"silent:{assignment_id}:{channel.value}"
    return f"notify:{assignment_id}:{channel.value}"


@dataclass(frozen=True, slots=True)
class SendTask:
    """Одна попытка отправки: назначение, канал, номер попытки (с 1) и резервная ли она (FR-51).

    purpose — что отправляем: уведомление об алерте или тихое письмо о его авто-закрытии (FR-44).
    """

    assignment_id: UUID
    channel: Channel
    attempt: int = 1
    is_fallback: bool = False
    purpose: TemplatePurpose = TemplatePurpose.ALERT

    def to_job(self, run_at: datetime) -> NewJob:
        """Задача scheduled_jobs для этой попытки."""
        return NewJob(
            kind=JobKind.SEND_NOTIFICATION,
            run_at=run_at,
            arguments={
                "assignment_id": str(self.assignment_id),
                "channel": self.channel.value,
                "attempt": str(self.attempt),
                "fallback": "1" if self.is_fallback else "0",
                "purpose": self.purpose.value,
            },
            dedup_key=notification_dedup_key(self.assignment_id, self.channel, self.purpose),
        )

    @classmethod
    def from_job(cls, job: ClaimedJob) -> "SendTask":
        """Попытка из аргументов взятой задачи."""
        arguments = job.arguments
        return cls(
            assignment_id=UUID(arguments["assignment_id"]),
            channel=Channel(arguments["channel"]),
            attempt=int(arguments["attempt"]),
            is_fallback=arguments.get("fallback") == "1",
            # Задачи, поставленные до этапа 4, без purpose — это уведомления об алерте.
            purpose=TemplatePurpose(arguments.get("purpose", TemplatePurpose.ALERT.value)),
        )


@dataclass(frozen=True, slots=True)
class DigestTask:
    """Сводка для сотрудника по каналу (AGENTS 4, п. 26).

    assignment_ids пусты у первой попытки (состав берётся из журнала доставки); повтор несёт тот же состав,
    чтобы сводка после временного сбоя ушла с теми же алертами.
    """

    employee_id: UUID
    channel: Channel
    attempt: int = 1
    assignment_ids: tuple[UUID, ...] = ()

    def to_job(self, run_at: datetime) -> NewJob:
        """Задача отправки сводки; одна активная на сотрудника и канал."""
        return NewJob(
            kind=JobKind.SEND_NOTIFICATION,
            run_at=run_at,
            arguments={
                "scope": DIGEST_SCOPE,
                "employee_id": str(self.employee_id),
                "channel": self.channel.value,
                "attempt": str(self.attempt),
                "assignments": ",".join(str(assignment_id) for assignment_id in self.assignment_ids),
            },
            dedup_key=f"digest:{self.employee_id}:{self.channel.value}",
        )

    @classmethod
    def from_job(cls, job: ClaimedJob) -> "DigestTask":
        """Сводка из аргументов взятой задачи."""
        arguments = job.arguments
        listed = arguments.get("assignments", "")
        assignment_ids = tuple(UUID(item) for item in listed.split(",") if item)
        employee_id = UUID(arguments["employee_id"])
        return cls(employee_id, Channel(arguments["channel"]), int(arguments["attempt"]), assignment_ids)


async def schedule_initial_sends(jobs: ScheduledJobQueue, assignment: AlertAssignment, run_at: datetime) -> None:
    """Первые попытки по всем основным каналам назначения — сразу (FR-50: каждый канал отдельно)."""
    for channel in assignment.channels:
        await jobs.schedule(SendTask(assignment.id, channel).to_job(run_at))


async def cancel_pending_sends(jobs: ScheduledJobQueue, assignments: Sequence[AlertAssignment]) -> None:
    """Отменяет ещё не начатые отправки: алерт закрыт, уведомлять о нём больше не нужно."""
    for assignment in assignments:
        channels = list(assignment.channels)
        if assignment.fallback_channel is not None:
            channels.append(assignment.fallback_channel)
        for channel in channels:
            await jobs.cancel(notification_dedup_key(assignment.id, channel))


SILENT_RESOLVE_CHANNEL = Channel.MAIL
"""Тихое уведомление об авто-закрытии уходит на email (FR-44): без кнопок, без резервного канала, без сводки."""


async def schedule_silent_resolve(jobs: ScheduledJobQueue, assignment: AlertAssignment, run_at: datetime) -> None:
    """Ставит тихое письмо ответственному об авто-закрытии алерта (FR-44; AGENTS 4, п. 7)."""
    task = SendTask(assignment.id, SILENT_RESOLVE_CHANNEL, purpose=TemplatePurpose.SILENT_RESOLVE)
    await jobs.schedule(task.to_job(run_at))
