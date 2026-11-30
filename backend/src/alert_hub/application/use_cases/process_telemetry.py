"""Сценарий Ingestion: принять одно сообщение трекера PFT (ТЗ 5.2, 5.3; NFR-1, NFR-2; AGENTS 4, пп. 18, 19).

Один и тот же сценарий обрабатывает сообщения из брокера и дозапрошенные через REST,
поэтому дубли между двумя путями отсекаются одной дедупликацией по message_id.
"""

from dataclasses import dataclass
from enum import StrEnum

import structlog

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWork, IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParameters, IngestionParametersSource
from alert_hub.application.ports.telemetry import (
    DeadLetter,
    InvalidTelemetryError,
    RawTelemetry,
    TelemetryParser,
)
from alert_hub.application.use_cases.gap_recovery_job import GapRecoveryTask, gap_recovery_job
from alert_hub.application.use_cases.sequence_tracker import SequenceTracker, SequenceVerdict
from alert_hub.domain.liveness.device_clock import DeviceClockPolicy, is_device_clock_valid
from alert_hub.domain.liveness.seen_sensors import seen_sensors
from alert_hub.domain.models.telemetry import TelemetryMessage

logger = structlog.get_logger(__name__)

PFT_SOURCE = "pft"


class IngestionOutcome(StrEnum):
    """Итог обработки. ACCEPTED и DUPLICATE подтверждаются (ack), REJECTED уходит в DLQ."""

    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class ProcessTelemetryDependencies:
    """Порты, которые нужны сценарию."""

    unit_of_work: IngestionUnitOfWorkFactory
    parser: TelemetryParser
    parameters: IngestionParametersSource
    last_seen_cache: LastSeenCache
    clock: Clock


class ProcessTelemetry:
    """Проверка по контракту, дедупликация, контроль seq, LastSeen."""

    def __init__(self, dependencies: ProcessTelemetryDependencies) -> None:
        self._deps = dependencies

    async def execute(self, raw: RawTelemetry) -> IngestionOutcome:
        """Обрабатывает сообщение и возвращает итог.

        Всё, что сценарий пишет в PostgreSQL (ProcessedMessage, seq, задача дозапроса), коммитится
        одной транзакцией до возврата: вызывающий делает ack только после этого (NFR-1).
        Исключение наружу означает временный сбой — сообщение нужно повторить.
        """
        try:
            message = self._deps.parser.parse(raw.routing_key, raw.body)
        except InvalidTelemetryError as error:
            await self._reject(raw, error)
            return IngestionOutcome.REJECTED
        structlog.contextvars.bind_contextvars(message_id=str(message.message_id), unit_id=message.unit_id)
        try:
            return await self._accept(message, raw)
        finally:
            structlog.contextvars.unbind_contextvars("message_id", "unit_id")

    async def _accept(self, message: TelemetryMessage, raw: RawTelemetry) -> IngestionOutcome:
        parameters = await self._deps.parameters.load()
        async with self._deps.unit_of_work() as unit_of_work:
            # Атомарная регистрация (INSERT ... ON CONFLICT DO NOTHING), а не SELECT, затем INSERT (AGENTS 9.2).
            is_new = await unit_of_work.processed_messages.register(message.message_id, message.recorded_at)
            if not is_new:
                logger.info("telemetry_duplicate", origin=raw.origin.value)
                return IngestionOutcome.DUPLICATE
            await self._track_sequence(unit_of_work, message, parameters)
            await unit_of_work.commit()
        await self._update_last_seen(message, parameters)
        return IngestionOutcome.ACCEPTED

    async def _track_sequence(
        self, unit_of_work: IngestionUnitOfWork, message: TelemetryMessage, parameters: IngestionParameters
    ) -> None:
        await unit_of_work.units.lock(message.unit_id)
        current = await unit_of_work.units.get_sequence(message.unit_id)
        decision = SequenceTracker(parameters.seq_reset_tolerance).execute(current, message)
        if decision.sequence != current:
            await unit_of_work.units.save_sequence(decision.sequence)
        if decision.gap is not None:
            # Задача пишется в той же транзакции: пропуск не потеряется, даже если воркер упадёт после ack.
            task = GapRecoveryTask(unit_id=message.unit_id, gap=decision.gap)
            await unit_of_work.jobs.schedule(gap_recovery_job(task, self._deps.clock.now()))
            logger.warning("telemetry_gap_detected", seq=message.seq, first_missing=decision.gap.first_seq,
                           last_missing=decision.gap.last_seq)  # fmt: skip
        if decision.verdict is SequenceVerdict.RESET:
            logger.warning("telemetry_seq_reset", seq=message.seq, epoch=decision.sequence.epoch)

    async def _update_last_seen(self, message: TelemetryMessage, parameters: IngestionParameters) -> None:
        policy = DeviceClockPolicy(parameters.clock_future_tolerance, parameters.pft_history_limit)
        if not is_device_clock_valid(message.recorded_at, message.received_at, policy):
            # Неверные часы устройства не должны сдвигать LastSeen: иначе молчание трекера спрячется (п. 18).
            logger.warning("telemetry_clock_invalid", recorded_at=message.recorded_at.isoformat(),
                           received_at=message.received_at.isoformat())  # fmt: skip
            return
        try:
            await self._deps.last_seen_cache.remember_all(seen_sensors(message))
        except Exception as error:  # Redis — только кэш: его сбой не повод терять сообщение (AGENTS 4, п. 25)
            logger.warning("last_seen_cache_unavailable", error_type=type(error).__name__)

    async def _reject(self, raw: RawTelemetry, error: InvalidTelemetryError) -> None:
        dead_letter = DeadLetter(
            source=PFT_SOURCE,
            routing_key=raw.routing_key,
            message_id=error.message_id,
            error=error.reason,
            body=raw.body,
        )
        async with self._deps.unit_of_work() as unit_of_work:
            await unit_of_work.dead_letters.record(dead_letter)
            await unit_of_work.commit()
        # TECH-DLQ подключается на этапе 2 (AGENTS 4, п. 14); пока — запись в dlq_messages и лог.
        logger.error("telemetry_rejected", routing_key=raw.routing_key, origin=raw.origin.value, reason=error.reason)
