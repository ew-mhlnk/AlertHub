"""Периодическая проверка молчания (scheduled_jobs.kind = liveness_check): FR-7, затем FR-8…FR-10 (ТЗ 9, этап 5).

Порядок важен для FR-15: сначала решается, есть ли связь с PFT. Пока её нет, алерты FR-8 и FR-9 не
открываются — остановка PFT даёт один FR-7, а не по алерту на каждый трекер. Одна задача на кластер
(dedup_key), поэтому две реплики не проверяют одновременно (NFR-4).
"""

from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import LivenessParameters, LivenessParametersSource, LivenessUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.apply_silence_plan import ApplySilencePlan
from alert_hub.application.use_cases.load_silence_snapshot import LoadSilenceSnapshot
from alert_hub.application.use_cases.pft_link_alert import PftLinkAlert
from alert_hub.domain.liveness.link import is_link_lost, silence_opening_allowed
from alert_hub.domain.liveness.silence_plan import plan_silence

logger = structlog.get_logger(__name__)

LIVENESS_JOB_KEY = "liveness_check"


@dataclass(frozen=True, slots=True)
class CheckLivenessDependencies:
    """Порты и шаги проверки."""

    unit_of_work: LivenessUnitOfWorkFactory
    parameters: LivenessParametersSource
    clock: Clock
    link_alert: PftLinkAlert
    snapshot: LoadSilenceSnapshot
    apply: ApplySilencePlan


class CheckLiveness:
    """Связь с PFT (FR-7) и молчание трекеров и датчиков (FR-8, FR-9), закрытие FR-10."""

    periodic = True

    def __init__(self, dependencies: CheckLivenessDependencies) -> None:
        self._deps = dependencies

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Выполняет проверку и возвращает следующий запуск через liveness_check_interval_sec."""
        parameters = await self._deps.parameters.load()
        opening_allowed = await self._check_link(parameters)
        now = self._deps.clock.now()
        snapshot = await self._deps.snapshot.execute(now, opening_allowed)
        applied = await self._deps.apply.execute(plan_silence(snapshot))
        logger.info("liveness_checked", units=len(snapshot.units), opening_allowed=opening_allowed,
                    opened=applied.opened, resolved=applied.resolved, raised=applied.raised,
                    failed=applied.failed)  # fmt: skip
        return next_liveness_job(self._deps.clock.now() + parameters.check_interval)

    async def _check_link(self, parameters: LivenessParameters) -> bool:
        # FR-7 открывается и закрывается под блокировкой pft_link — так же, как приём heartbeat.
        async with self._deps.unit_of_work() as unit_of_work:
            state = await unit_of_work.pft_link.lock()
            now = self._deps.clock.now()
            lost = is_link_lost(state, now, parameters.heartbeat_timeout)
            if lost:
                await self._deps.link_alert.raise_lost(unit_of_work, state)
            else:
                await self._deps.link_alert.resolve(unit_of_work, now)
            await unit_of_work.commit()
        return silence_opening_allowed(state, lost, now)


def next_liveness_job(run_at: datetime) -> NewJob:
    """Следующая проверка. dedup_key — одна задача на кластер (NFR-4)."""
    return NewJob(kind=JobKind.LIVENESS_CHECK, run_at=run_at, dedup_key=LIVENESS_JOB_KEY)
