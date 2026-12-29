"""HTTP-схемы проверки документов перед рейсом (contracts/openapi.yaml: TripCheckRequest, TripCheckResult; FR-20)."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

TmsId = Annotated[str, Field(min_length=1, max_length=64)]


class TripCheckRequestBody(BaseModel):
    """Кого и что проверить. Идентификаторы — из TMS; плановое начало — только с часовым поясом (NFR-6)."""

    model_config = ConfigDict(extra="forbid")

    tms_trip_id: TmsId | None = None
    driver_tms_employee_id: TmsId
    tractor_id: TmsId
    trailer_id: TmsId
    planned_start: AwareDatetime | None = None


class DocumentProblemBody(BaseModel):
    """Проблемный документ: expired — FR-5, expiring — FR-6."""

    subject_kind: Literal["driver", "tractor", "trailer"]
    subject_id: str
    document_type: str
    valid_until: date
    problem: Literal["expired", "expiring"]


class TripCheckResultBody(BaseModel):
    """Итог проверки. Решение блокировать рейс принимает TMS (FR-20)."""

    ok: bool
    problems: list[DocumentProblemBody]
    alert_id: UUID | None


class DocumentTypeBody(BaseModel):
    """Тип документа и чей он (D-23)."""

    subject_kind: Literal["driver", "tractor", "trailer"]
    document_type: str


class DocumentTypeListBody(BaseModel):
    """Все типы документов, которые есть в TMS."""

    items: list[DocumentTypeBody]
