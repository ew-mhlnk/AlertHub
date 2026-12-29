"""HTTP TmsBridge: документы рейса и состояние копии (ТЗ 5.8; AGENTS 4, пп. 9, 29). Только внутренняя сеть."""

from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Protocol

import oracledb
import structlog
from fastapi import APIRouter, HTTPException, Query, Response

from tms_bridge.status import BridgeStatus
from tms_bridge.tms_rows import Row

logger = structlog.get_logger(__name__)

TmsKey = Annotated[int | None, Query(ge=1)]


class DocumentsSource(Protocol):
    """Откуда берутся документы."""

    async def documents(self, subjects: Mapping[str, int | None]) -> Sequence[Row]:
        """Действующие документы участников рейса."""
        ...


def build_router(source: DocumentsSource, status: BridgeStatus) -> APIRouter:
    """Маршруты с уже собранными зависимостями: глобального состояния у сервиса нет."""
    router = APIRouter()

    @router.get("/documents")
    async def documents(driver: TmsKey = None, tractor: TmsKey = None, trailer: TmsKey = None) -> dict[str, Any]:
        """Документы по contracts/tms-documents.schema.json. Сбой Oracle — 503: «не знаем» не значит «всё в порядке»."""
        try:
            rows = await source.documents({"driver": driver, "tractor": tractor, "trailer": trailer})
        except oracledb.Error as error:
            logger.error("documents_read_failed", error=type(error).__name__)
            raise HTTPException(status_code=503, detail="oracle_unavailable") from error
        return {"items": [_document(row) for row in rows]}

    @router.get("/health/live")
    async def live() -> dict[str, str]:
        """Процесс жив."""
        return {"status": "ok"}

    @router.get("/health/ready")
    async def ready(response: Response) -> dict[str, Any]:
        """503, если ведущая копия давно не сверялась с TMS."""
        if not status.is_ready:
            response.status_code = 503
        return {"ready": status.is_ready, "role": status.role.value, "sync_age_sec": status.sync_age_sec}

    return router


def _document(row: Row) -> dict[str, Any]:
    warn_days = row["WARN_DAYS"]
    return {
        "subject_kind": row["SUBJECT_KIND"],
        "subject_id": str(int(row["SUBJECT_ID"])),
        "document_type": row["DOCUMENT_TYPE"],
        "valid_until": row["VALID_UNTIL"].date().isoformat(),
        "warn_days": None if warn_days is None or warn_days < 0 else int(warn_days),
    }
