"""Таймеры эскалации в scheduled_jobs: постановка, отмена, разбор аргументов (FR-40, FR-44; NFR-4, NFR-5).

Таймер — строка в PostgreSQL, а не asyncio-задача: рестарт или падение реплики его не теряет (AGENTS 3, п. 5).
Один активный таймер на назначение (dedup_key): повторная постановка ничего не дублирует.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob, ScheduledJobQueue
from alert_hub.domain.alerts.escalation import EscalationReason
from alert_hub.domain.models.alert import AlertAssignment


def escalation_dedup_key(assignment_id: UUID) -> str:
    """Ключ таймера SLA назначения."""
    return f"escalation:{assignment_id}"


@dataclass(frozen=True, slots=True)
class EscalationRequest:
    """Что эскалировать и почему. Из задачи scheduled_jobs приходит только sla_expired."""

    assignment_id: UUID
    reason: EscalationReason

    @classmethod
    def from_job(cls, job: ClaimedJob) -> "EscalationRequest":
        """Запрос из аргументов взятой задачи."""
        return cls(UUID(job.arguments["assignment_id"]), EscalationReason(job.arguments["reason"]))


def sla_timer(assignment: AlertAssignment) -> NewJob:
    """Таймер «SLA истёк» на sla_deadline назначения (диаграмма 9: «запланировать проверку на +15 мин»)."""
    return NewJob(
        kind=JobKind.ESCALATION,
        run_at=assignment.sla_deadline,
        arguments={"assignment_id": str(assignment.id), "reason": EscalationReason.SLA_EXPIRED.value},
        dedup_key=escalation_dedup_key(assignment.id),
    )


async def schedule_sla_timer(jobs: ScheduledJobQueue, assignment: AlertAssignment) -> None:
    """Ставит таймер в текущей транзакции — вместе с назначением (AGENTS 3, п. 10)."""
    await jobs.schedule(sla_timer(assignment))


async def cancel_sla_timers(jobs: ScheduledJobQueue, assignments: Sequence[AlertAssignment]) -> None:
    """Отменяет ещё не сработавшие таймеры: получатель ответил или алерт закрыт (диаграмма 9, FR-44)."""
    for assignment in assignments:
        await jobs.cancel(escalation_dedup_key(assignment.id))
