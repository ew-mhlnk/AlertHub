"""Проверка документов по расписанию через scheduled_jobs (ТЗ 5.8; FR-22; AGENTS 3, п. 5; 4, п. 27).

- documents_check — проверка одного рейса: после trip.opened / trip.closed и из ежесуточного обхода.
  Ставится в той же транзакции, что и снимок рейса; TmsBridge вызывается уже вне её.
- documents_daily_check — раз в сутки ставит documents_check по каждому открытому рейсу. Одна задача
  на кластер (dedup_key), поэтому две реплики не проверяют дважды.
"""

from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.documents import DocumentsQuery
from alert_hub.application.ports.documents_store import DocumentsParametersSource, DocumentsUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments, DocumentCheckRequest
from alert_hub.application.use_cases.record_document_findings import CheckTrigger
from alert_hub.domain.models.trip import TRIP_CLOSED, TRIP_OPEN, Trip
from alert_hub.domain.rules.document_check import next_daily_run

logger = structlog.get_logger(__name__)

DAILY_JOB_KEY = "documents_daily_check"


def documents_check_job(tms_trip_id: str, trigger: CheckTrigger, run_at: datetime) -> NewJob:
    """Проверка документов одного рейса. Один повод — одна задача на рейс (dedup_key)."""
    arguments = {"tms_trip_id": tms_trip_id, "trigger": trigger.value}
    return NewJob(JobKind.DOCUMENTS_CHECK, run_at, arguments, f"documents_check:{tms_trip_id}:{trigger.value}")


def next_documents_daily_job(run_at: datetime) -> NewJob:
    """Следующий ежесуточный обход открытых рейсов."""
    return NewJob(kind=JobKind.DOCUMENTS_DAILY_CHECK, run_at=run_at, dedup_key=DAILY_JOB_KEY)


class RunTripDocumentsCheck:
    """Обработчик documents_check. Сбой TmsBridge — исключение: исполнитель повторит задачу с паузой."""

    periodic = False

    def __init__(self, unit_of_work: DocumentsUnitOfWorkFactory, check: CheckTripDocuments) -> None:
        self._unit_of_work = unit_of_work
        self._check = check

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Проверяет рейс по сохранённому снимку: водитель, тягач и прицеп из TMS."""
        tms_trip_id = job.arguments["tms_trip_id"]
        trigger = CheckTrigger(job.arguments["trigger"])
        async with self._unit_of_work() as unit_of_work:
            trip = await unit_of_work.trips.find_by_tms_trip_id(tms_trip_id)
        if trip is None:
            logger.warning("documents_check_trip_missing", tms_trip_id=tms_trip_id)
            return None
        if trigger is CheckTrigger.DAILY and trip.status == TRIP_CLOSED:
            return None  # Рейс закрылся, пока задача ждала: его проверила задача trip.closed.
        planned_end = trip.planned_end if trip.status == TRIP_OPEN else None
        await self._check.execute(DocumentCheckRequest(_query(trip), trigger, tms_trip_id, planned_end=planned_end))
        return None


class ScheduleDailyDocumentsChecks:
    """Обработчик documents_daily_check: задача проверки на каждый открытый рейс и следующий обход."""

    periodic = True

    def __init__(
        self, unit_of_work: DocumentsUnitOfWorkFactory, parameters: DocumentsParametersSource, clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._parameters = parameters
        self._clock = clock

    async def ensure_scheduled(self) -> None:
        """При старте воркера: первый обход — сразу, если задачи обхода ещё нет (dedup_key, одна на кластер)."""
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.jobs.schedule(next_documents_daily_job(self._clock.now()))
            await unit_of_work.commit()

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает следующий обход в documents_daily_check_hour по местному времени."""
        parameters = await self._parameters.load()
        now = self._clock.now()
        scheduled = 0
        async with self._unit_of_work() as unit_of_work:
            for tms_trip_id in await unit_of_work.document_checks.open_trip_ids():
                if await unit_of_work.jobs.schedule(documents_check_job(tms_trip_id, CheckTrigger.DAILY, now)):
                    scheduled += 1
            await unit_of_work.commit()
        logger.info("documents_daily_check_scheduled", trips=scheduled)
        return next_documents_daily_job(next_daily_run(now, parameters.zone, parameters.daily_check_hour))


def _query(trip: Trip) -> DocumentsQuery:
    return DocumentsQuery(trip.tms_driver_id, trip.tms_tractor_id, trip.tms_trailer_id)
