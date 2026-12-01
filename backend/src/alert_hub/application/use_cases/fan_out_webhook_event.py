"""Рассылка события алерта подписчикам: одна задача события → по задаче отправки на подписку (ТЗ 7.2; п. 28).

Тело собирается здесь один раз и одинаково во всех повторах (тот же event_id). В нём нет персональных
данных и координат (contracts/webhook-events.schema.json; AGENTS 4, п. 23). Статус алерта — на момент рассылки.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

import structlog

from alert_hub.application.ports.alerts import AlertRepository, AssignmentRepository
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob, ScheduledJobQueue
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.application.ports.webhooks import WebhookSubscriptions
from alert_hub.application.use_cases.webhook_jobs import WebhookDeliveryTask, WebhookEventTask
from alert_hub.domain.models.alert import Alert, AlertAssignment

logger = structlog.get_logger(__name__)

SCHEMA_VERSION = "1.0"


class WebhookFanOutStore(UnitOfWork, Protocol):
    """Транзакция рассылки: чтение алерта и подписок, постановка отправок."""

    @property
    def alerts(self) -> AlertRepository:
        """Алерты."""
        ...

    @property
    def assignments(self) -> AssignmentRepository:
        """Назначения."""
        ...

    @property
    def webhooks(self) -> WebhookSubscriptions:
        """Подписки."""
        ...

    @property
    def jobs(self) -> ScheduledJobQueue:
        """Задачи."""
        ...


class FanOutWebhookEvent:
    """Обработчик задачи send_webhook со scope webhook_fanout."""

    periodic = False

    def __init__(self, unit_of_work: Callable[[], WebhookFanOutStore], clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Ставит отправку каждой активной подписке на этот тип события."""
        task = WebhookEventTask.from_job(job)
        async with self._unit_of_work() as store:
            subscriptions = await store.webhooks.active_for(task.event_type)
            alert = await store.alerts.get(task.alert_id)
            if not subscriptions or alert is None:
                return None
            assignment = (
                None if task.assignment_id is None else await store.assignments.get_assignment(task.assignment_id)
            )
            body = json.dumps(_payload(task, alert, assignment), ensure_ascii=False, separators=(",", ":"))
            now = self._clock.now()
            for subscription in subscriptions:
                await store.jobs.schedule(WebhookDeliveryTask(subscription.id, task.event_id, body).to_job(now))
            await store.commit()
        logger.info("webhook_fanned_out", event_type=task.event_type, subscriptions=len(subscriptions))
        return None


def _payload(task: WebhookEventTask, alert: Alert, assignment: AlertAssignment | None) -> dict[str, object]:
    data: dict[str, object] = {"alert": _alert(alert)}
    if assignment is not None:
        data["assignment"] = {
            "id": str(assignment.id),
            "employee_id": str(assignment.employee_id),
            "level": assignment.level,
            "status": assignment.status.value,
            "reaction": task.reaction,
            "reacted_at": _utc(assignment.reacted_at),
        }
    return {"event_id": str(task.event_id), "event_type": task.event_type, "schema_version": SCHEMA_VERSION,
            "occurred_at": _utc(task.occurred_at), "data": data}  # fmt: skip


def _alert(alert: Alert) -> dict[str, object]:
    return {
        "id": str(alert.id),
        "type_code": alert.type_code,
        "severity": alert.severity.value,
        "status": alert.status.value,
        "resolution": None if alert.resolution is None else alert.resolution.value,
        "late": alert.late,
        "tms_trip_id": alert.criteria_snapshot.tms_trip_id,
        "unit_id": alert.unit_id,
        "compartment": alert.compartment,
        "triggered_at": _utc(alert.triggered_at),
        "resolved_at": _utc(alert.resolved_at),
    }


def _utc(value: datetime | None) -> str | None:
    # RFC 3339 с Z, как в API (NFR-6).
    return None if value is None else value.astimezone(UTC).isoformat().replace("+00:00", "Z")
