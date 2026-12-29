"""GET /api/v1/document-types — какие типы документов есть в TMS: по ним в консоли выбирают, что проверять (D-23).

Сам выбор хранится в параметре documents_unchecked_types и правится через справочник parameters.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from alert_hub.api.auth import require_access
from alert_hub.api.schemas.checks import DocumentTypeBody, DocumentTypeListBody
from alert_hub.api.v1.routers.console_access import console
from alert_hub.application.ports.callers import Caller

router = APIRouter(prefix="/api/v1", tags=["directories"])


@router.get("/document-types", response_model=DocumentTypeListBody, operation_id="listDocumentTypes")
async def list_document_types(
    request: Request, _caller: Annotated[Caller, Depends(require_access("listDocumentTypes"))]
) -> DocumentTypeListBody:
    """Типы документов водителей, тягачей и прицепов. TmsBridge не отвечает — 503 documents_unavailable."""
    source = console(request).document_types
    if source is None:
        raise RuntimeError("Источник типов документов не собран: роутер подключается только вместе с ним")
    types = await source.list_types()
    return DocumentTypeListBody(
        items=[DocumentTypeBody(subject_kind=item.subject_kind.value, document_type=item.name) for item in types]
    )
