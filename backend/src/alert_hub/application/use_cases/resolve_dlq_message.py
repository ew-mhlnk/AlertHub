"""Разбор DLQ дежурным: POST /api/v1/dlq/messages/{id}/replay и /discard (AGENTS 4, п. 29; docs/runbooks «растёт DLQ»).

Повтор публикует сырое тело обратно в его exchange с тем же routing key; потребитель отсекает дубль
по message_id (NFR-2), поэтому повтор безопасен, даже если статус не успел сохраниться.
Каждое решение — в AuditLog с причиной.
"""

from dataclasses import dataclass
from uuid import UUID

import structlog

from alert_hub.application.ports.admin import (
    AdminUnitOfWorkFactory,
    DeadLetterReplayer,
    DlqMessageNotFoundError,
    DlqMessageResolvedError,
    DlqRecord,
    DlqStatus,
)
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DlqDecision:
    """Что сделать с сообщением, кто и почему. status — REPLAYED или DISCARDED."""

    message_id: UUID
    status: DlqStatus
    actor: Actor
    reason: str


class ResolveDlqMessage:
    """Повтор или выброс одного сообщения."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory, replayer: DeadLetterReplayer) -> None:
        self._unit_of_work = unit_of_work
        self._replayer = replayer

    async def execute(self, decision: DlqDecision) -> DlqRecord:
        """Ошибки: DlqMessageNotFoundError (404), DlqMessageResolvedError (409 — решение уже принято)."""
        async with self._unit_of_work() as store:
            record = await store.dlq.lock(decision.message_id)
            if record is None:
                raise DlqMessageNotFoundError("Сообщение DLQ не найдено")
            if record.status is not DlqStatus.NEW:
                raise DlqMessageResolvedError(f"Сообщение уже обработано: {record.status.value}")
            if decision.status is DlqStatus.REPLAYED:
                await self._replayer.replay(record)
            resolved = await store.dlq.resolve(record.id, decision.status, decision.actor.id or "system")
            await store.audit.append(AuditRecord(decision.actor, f"dlq.{decision.status.value}", "dlq_message",
                                                 str(record.id), decision.reason))  # fmt: skip
            await store.commit()
        logger.info("dlq_message_resolved", dlq_message_id=str(record.id), status=decision.status.value)
        return resolved
