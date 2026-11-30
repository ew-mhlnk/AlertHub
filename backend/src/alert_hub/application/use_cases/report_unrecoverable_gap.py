"""Дозапрос не вернул часть пропущенных seq: технический алерт TECH-GAP по трекеру (AGENTS 4, пп. 1, 14)."""

import structlog

from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.use_cases.gap_recovery_job import GapRecoveryTask
from alert_hub.application.use_cases.raise_technical_alert import TECH_GAP, RaiseTechnicalAlert, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues

logger = structlog.get_logger(__name__)


class ReportUnrecoverableGap:
    """В хранилище PFT нет части сообщений: дальше дозапрос не поможет, разбираются люди."""

    def __init__(self, unit_of_work: IngestionUnitOfWorkFactory, technical_alerts: RaiseTechnicalAlert) -> None:
        self._unit_of_work = unit_of_work
        self._technical_alerts = technical_alerts

    async def execute(self, task: GapRecoveryTask, missing: int) -> None:
        """Открывает TECH-GAP или пишет повтор в журнал открытого алерта трекера."""
        details = (
            ("first_seq", str(task.gap.first_seq)),
            ("last_seq", str(task.gap.last_seq)),
            ("missing", str(missing)),
        )
        issue = TechnicalIssue(DedupValues(type_code=TECH_GAP, unit_id=task.unit_id), details)
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.units.lock(task.unit_id)
            await self._technical_alerts.execute(unit_of_work, issue)
            await unit_of_work.commit()
        logger.error("gap_not_fully_available", unit_id=task.unit_id, missing=missing)
