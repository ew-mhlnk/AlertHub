"""GapRecovery: дозапрос пропущенных seq через REST PFT (ТЗ 5.3, 5.1 п. 3; NFR-1)."""

import structlog

from alert_hub.application.ports.pft import PftClient
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.use_cases.gap_recovery_job import GapRecoveryTask, read_gap_recovery_task
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome, ProcessTelemetry
from alert_hub.application.use_cases.report_unrecoverable_gap import ReportUnrecoverableGap

logger = structlog.get_logger(__name__)


class RecoverGap:
    """Забирает из PFT сообщения диапазона seq и прогоняет их через тот же приём, что и сообщения брокера.

    Повторный запуск безопасен: уже обработанные сообщения отсекаются по message_id (NFR-2),
    поэтому задачу можно повторять после сбоя PFT сколько угодно раз.
    """

    periodic = False

    def __init__(
        self, pft: PftClient, process_telemetry: ProcessTelemetry, page_size: int, report_gap: ReportUnrecoverableGap
    ) -> None:
        self._pft = pft
        self._process_telemetry = process_telemetry
        self._page_size = page_size
        self._report_gap = report_gap

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Выполняет задачу gap_recovery. PftUnavailableError наружу — задача повторится позже."""
        task = read_gap_recovery_task(job.arguments)
        outcomes = await self._fetch_and_process(task)
        recovered = outcomes.count(IngestionOutcome.ACCEPTED)
        logger.info("gap_recovered", unit_id=task.unit_id, first_seq=task.gap.first_seq,
                    last_seq=task.gap.last_seq, recovered=recovered, received=len(outcomes))  # fmt: skip
        if len(outcomes) < task.gap.size:
            # В хранилище PFT нет части сообщений: дальше дозапрос не поможет — TECH-GAP (AGENTS 4, п. 1).
            await self._report_gap.execute(task, task.gap.size - len(outcomes))
        return None

    async def _fetch_and_process(self, task: GapRecoveryTask) -> list[IngestionOutcome]:
        outcomes: list[IngestionOutcome] = []
        next_seq: int | None = task.gap.first_seq
        while next_seq is not None and next_seq <= task.gap.last_seq:
            # Просим ровно остаток диапазона, чтобы не тянуть сообщения, которые и так придут из брокера.
            limit = min(self._page_size, task.gap.last_seq - next_seq + 1)
            page = await self._pft.telemetry_since(task.unit_id, next_seq, limit)
            for item in page.items:
                outcomes.append(await self._process_telemetry.execute(item))
            next_seq = page.next_from_seq
        return outcomes
