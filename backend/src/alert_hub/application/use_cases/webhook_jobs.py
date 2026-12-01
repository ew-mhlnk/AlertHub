"""Задачи webhooks в scheduled_jobs: событие → рассылка подписчикам → отправка каждому (AGENTS 3, пп. 5, 10; 4, п. 28).

Задача события ставится в той же транзакции, что и запись журнала (TimelineWithWebhooks): так ни одно
событие не теряется между коммитом и отправкой. Воркер раскладывает её на отправки по подпискам,
у каждой свои повторы. event_id — id записи журнала: одинаков во всех повторах.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.alerts import TimelineWriter
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob, ScheduledJobQueue
from alert_hub.domain.alerts.webhook_events import webhook_event_type
from alert_hub.domain.journal.timeline import TimelineEntry

FANOUT_SCOPE = "webhook_fanout"
DELIVERY_SCOPE = "webhook_delivery"


@dataclass(frozen=True, slots=True)
class WebhookEventTask:
    """Событие алерта для подписчиков."""

    event_id: UUID
    event_type: str
    alert_id: UUID
    occurred_at: datetime
    assignment_id: UUID | None = None
    reaction: str | None = None

    def to_job(self) -> NewJob:
        """Задача рассылки; выполняется сразу."""
        arguments = {
            "scope": FANOUT_SCOPE,
            "event_id": str(self.event_id),
            "event_type": self.event_type,
            "alert_id": str(self.alert_id),
            "occurred_at": self.occurred_at.isoformat(),
        }
        if self.assignment_id is not None:
            arguments["assignment_id"] = str(self.assignment_id)
        if self.reaction is not None:
            arguments["reaction"] = self.reaction
        return NewJob(JobKind.SEND_WEBHOOK, self.occurred_at, arguments, f"webhook:{self.event_id}")

    @classmethod
    def from_job(cls, job: ClaimedJob) -> "WebhookEventTask":
        """Событие из аргументов задачи."""
        arguments = job.arguments
        assignment_id = arguments.get("assignment_id")
        return cls(UUID(arguments["event_id"]), arguments["event_type"], UUID(arguments["alert_id"]),
                   datetime.fromisoformat(arguments["occurred_at"]),
                   None if assignment_id is None else UUID(assignment_id), arguments.get("reaction"))  # fmt: skip


@dataclass(frozen=True, slots=True)
class WebhookDeliveryTask:
    """Отправка готового тела одному подписчику. body — JSON по contracts/webhook-events.schema.json."""

    subscription_id: UUID
    event_id: UUID
    body: str

    def to_job(self, run_at: datetime) -> NewJob:
        """Задача отправки; повторы — повторы этой же задачи (run_due_jobs)."""
        arguments = {"scope": DELIVERY_SCOPE, "subscription_id": str(self.subscription_id),
                     "event_id": str(self.event_id), "body": self.body}  # fmt: skip
        return NewJob(JobKind.SEND_WEBHOOK, run_at, arguments, f"webhook:{self.event_id}:{self.subscription_id}")

    @classmethod
    def from_job(cls, job: ClaimedJob) -> "WebhookDeliveryTask":
        """Отправка из аргументов задачи."""
        arguments = job.arguments
        return cls(UUID(arguments["subscription_id"]), UUID(arguments["event_id"]), arguments["body"])


class TimelineWithWebhooks:
    """TimelineWriter, который вместе с записью журнала ставит задачу webhook (в той же транзакции)."""

    def __init__(self, timeline: TimelineWriter, jobs: ScheduledJobQueue) -> None:
        self._timeline = timeline
        self._jobs = jobs

    async def append(self, entry: TimelineEntry) -> None:
        """Пишет запись; если событие уходит подписчикам — ставит задачу рассылки."""
        await self._timeline.append(entry)
        event_type = webhook_event_type(entry.event)
        if event_type is None:
            return
        details = dict(entry.details)
        assignment_id = details.get("assignment_id")
        assignment = None if assignment_id is None else UUID(assignment_id)
        task = WebhookEventTask(entry.id, event_type, entry.alert_id, entry.recorded_at, assignment,
                                details.get("reaction"))  # fmt: skip
        await self._jobs.schedule(task.to_job())
