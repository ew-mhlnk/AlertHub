"""Задача дозапроса пропущенных seq в scheduled_jobs (ТЗ 5.3, 5.4; AGENTS 3, п. 5)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from alert_hub.application.ports.scheduled_jobs import JobKind, NewJob
from alert_hub.domain.models.telemetry import SeqRange


@dataclass(frozen=True, slots=True)
class GapRecoveryTask:
    """Что дозапросить: трекер и диапазон seq."""

    unit_id: str
    gap: SeqRange


def gap_recovery_job(task: GapRecoveryTask, run_at: datetime) -> NewJob:
    """Новая задача дозапроса. dedup_key не даёт поставить один и тот же диапазон дважды (NFR-4)."""
    return NewJob(
        kind=JobKind.GAP_RECOVERY,
        run_at=run_at,
        arguments={
            "unit_id": task.unit_id,
            "first_seq": str(task.gap.first_seq),
            "last_seq": str(task.gap.last_seq),
        },
        dedup_key=f"gap_recovery:{task.unit_id}:{task.gap.first_seq}-{task.gap.last_seq}",
    )


def read_gap_recovery_task(arguments: Mapping[str, str]) -> GapRecoveryTask:
    """Разбирает аргументы задачи обратно в GapRecoveryTask."""
    gap = SeqRange(first_seq=int(arguments["first_seq"]), last_seq=int(arguments["last_seq"]))
    return GapRecoveryTask(unit_id=arguments["unit_id"], gap=gap)
