"""Старт наблюдения за связью с PFT при запуске воркера (FR-7; AGENTS 4, п. 25: пауза после холодного старта).

После простоя Alert Hub LastSeen в PostgreSQL устарел на время простоя, а очередь ещё отдаёт накопленное.
Поэтому отсчёт FR-7 начинается с момента старта, а FR-8/FR-9 не открываются ещё liveness_grace_sec.
"""

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import LivenessParametersSource, LivenessUnitOfWorkFactory
from alert_hub.domain.liveness.link import grace_after

logger = structlog.get_logger(__name__)


class StartLivenessWatch:
    """Отмечает старт наблюдения. Пауза только продлевается, назначенная раньше не укорачивается."""

    def __init__(
        self, unit_of_work: LivenessUnitOfWorkFactory, parameters: LivenessParametersSource, clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._parameters = parameters
        self._clock = clock

    async def execute(self) -> None:
        """Записывает момент старта и конец паузы в pft_link."""
        parameters = await self._parameters.load()
        async with self._unit_of_work() as unit_of_work:
            state = await unit_of_work.pft_link.lock()
            now = self._clock.now()
            grace_until = grace_after(state.silence_grace_until, now, parameters.grace)
            await unit_of_work.pft_link.start_watch(now, grace_until)
            await unit_of_work.commit()
        logger.info("liveness_watch_started", silence_grace_until=grace_until.isoformat())
