"""Reconciler, сверка seq раз в 5 минут: GET /units/state против своих счётчиков (ТЗ 5.4; AGENTS 4, п. 19).

Ловит пропуски, которые не видны по seq: например, PFT записал показание к себе, но упал до публикации,
и следующего сообщения от трекера ещё не было (5.1, «известный риск без outbox»).

Трекер, последнее сообщение которого у PFT моложе reconcile_in_flight_grace, пропускается: это сообщение,
скорее всего, ещё в очереди, а пропуск у трекера, который продолжает писать, найдёт SequenceTracker по seq.
Без этого под нагрузкой (NFR-3) каждый трекер давал ложный дозапрос (AGENTS 4, п. 30).
"""

from dataclasses import dataclass, replace
from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParametersSource
from alert_hub.application.ports.pft import PftClient, PftUnitState
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.gap_recovery_job import GAP_FROM_RECONCILE, GapRecoveryTask, gap_recovery_job
from alert_hub.domain.models.telemetry import SeqRange
from alert_hub.domain.models.unit import UnitSequence

logger = structlog.get_logger(__name__)

UNITS_STATE_SCOPE = "units_state"


@dataclass(frozen=True, slots=True)
class ReconcileDependencies:
    """Порты сверки."""

    unit_of_work: IngestionUnitOfWorkFactory
    pft: PftClient
    parameters: IngestionParametersSource
    clock: Clock


class ReconcileUnitsState:
    """Сравнивает last_seq PFT со своим по каждому трекеру и ставит дозапрос разницы."""

    periodic = True

    def __init__(self, dependencies: ReconcileDependencies) -> None:
        self._deps = dependencies

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Выполняет сверку и возвращает следующий запуск через units_state_interval.

        Свои счётчики читаются одним запросом без блокировок (NFR-3: 5 000 трекеров), транзакция с
        блокировкой открывается только для расхождений, и под блокировкой расхождение проверяется заново.
        """
        parameters = await self._deps.parameters.load()
        states = await self._deps.pft.units_state()
        async with self._deps.unit_of_work() as unit_of_work:
            known = await unit_of_work.units.known_last_seqs()
        settled_before = self._deps.clock.now() - parameters.reconcile_in_flight_grace
        differing = [state for state in states if state.unit_id in known and known[state.unit_id] != state.last_seq]
        settled = [state for state in differing if _settled(state, settled_before)]
        for state in settled:
            await self._reconcile_unit(state)
        in_flight = len(differing) - len(settled)
        logger.info("reconcile_finished", units=len(states), differing=len(differing), in_flight=in_flight)
        return next_units_state_job(self._deps.clock.now() + parameters.units_state_interval)

    async def _reconcile_unit(self, state: PftUnitState) -> None:
        async with self._deps.unit_of_work() as unit_of_work:
            # Трекер без счётчика ещё не писал: точку отсчёта задаст его первое сообщение (SequenceTracker),
            # поэтому такие трекеры в сверку не попадают (known_last_seqs их не содержит).
            await unit_of_work.units.lock(state.unit_id)
            current = await unit_of_work.units.get_sequence(state.unit_id)
            if current is None or current.last_seq == state.last_seq:
                return
            if state.last_seq > current.last_seq:
                gap = SeqRange(first_seq=current.last_seq + 1, last_seq=state.last_seq)
                task = GapRecoveryTask(unit_id=state.unit_id, gap=gap)
                await unit_of_work.jobs.schedule(gap_recovery_job(task, self._deps.clock.now(), GAP_FROM_RECONCILE))
                logger.warning("reconcile_gap_detected", unit_id=state.unit_id, first_missing=gap.first_seq,
                               last_missing=gap.last_seq)  # fmt: skip
            await unit_of_work.units.save_sequence(_aligned_with_pft(current, state))
            await unit_of_work.commit()


def _settled(state: PftUnitState, settled_before: datetime) -> bool:
    return state.last_recorded_at is None or state.last_recorded_at <= settled_before


def _aligned_with_pft(current: UnitSequence, state: PftUnitState) -> UnitSequence:
    if state.last_seq > current.last_seq:
        # Диапазон уже стоит на дозапрос, поэтому сдвигаем счётчик: тот же пропуск не поставится второй раз.
        recorded_at = state.last_recorded_at or current.last_recorded_at
        return replace(current, last_seq=state.last_seq, last_recorded_at=recorded_at)
    # У PFT seq меньше нашего — счётчик трекера сброшен (замена или перепрошивка, п. 19).
    logger.warning("reconcile_seq_reset", unit_id=state.unit_id, pft_last_seq=state.last_seq,
                   known_last_seq=current.last_seq)  # fmt: skip
    return UnitSequence(state.unit_id, current.epoch + 1, state.last_seq, state.last_recorded_at)


def next_units_state_job(run_at: datetime) -> NewJob:
    """Следующий запуск сверки seq. dedup_key — одна такая задача на весь кластер (NFR-4)."""
    return NewJob(
        kind=JobKind.RECONCILE,
        run_at=run_at,
        arguments={"scope": UNITS_STATE_SCOPE},
        dedup_key=f"reconcile:{UNITS_STATE_SCOPE}",
    )
