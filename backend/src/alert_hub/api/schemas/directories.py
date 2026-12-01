"""HTTP-схемы справочников: DirectoryHead, Directory, DirectoryReplace и ETag / If-Match (contracts/openapi.yaml).

ETag — номер ревизии в кавычках ("12"), как требует HTTP; If-Match принимается и без кавычек.
"""

import re
from typing import Any

from pydantic import BaseModel, Field

from alert_hub.api.schemas.reactions import StrictBody
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.directories import DirectoryContent, DirectoryHead, UnknownDirectoryError
from alert_hub.domain.directories.names import DirectoryName

_REVISION = re.compile(r'^(?:W/)?"?(\d{1,9})"?$')


class IfMatchMissingError(Exception):
    """PUT без If-Match: 428 precondition_required."""


class IfMatchInvalidError(Exception):
    """If-Match не номер ревизии: 400 invalid_request."""


class DirectoryHeadBody(BaseModel):
    """Справочник без записей."""

    name: str
    revision: int
    changed_at: UtcDateTime | None


class DirectoryBody(DirectoryHeadBody):
    """Справочник с записями."""

    items: list[dict[str, Any]]


class DirectoryListBody(BaseModel):
    """Перечень справочников."""

    items: list[DirectoryHeadBody]


class DirectoryReplaceBody(StrictBody):
    """Новое содержимое и причина изменения."""

    reason: str = Field(min_length=3, max_length=2000)
    items: list[dict[str, Any]] = Field(max_length=10000)


def directory_name(raw: str) -> DirectoryName:
    """Имя из пути; неизвестное — 404."""
    try:
        return DirectoryName(raw)
    except ValueError:
        raise UnknownDirectoryError(f"Справочника {raw!r} нет") from None


def expected_revision(if_match: str | None) -> int:
    """Ревизия из If-Match."""
    if if_match is None or not if_match.strip():
        raise IfMatchMissingError("Передайте If-Match с ревизией из ETag справочника")
    match = _REVISION.match(if_match.strip())
    if match is None:
        raise IfMatchInvalidError("If-Match должен содержать номер ревизии из ETag")
    return int(match.group(1))


def etag(revision: int) -> str:
    """Значение заголовка ETag."""
    return f'"{revision}"'


def head_body(head: DirectoryHead) -> DirectoryHeadBody:
    """Ответ DirectoryHead."""
    return DirectoryHeadBody(name=head.name.value, revision=head.revision, changed_at=head.changed_at)


def directory_body(content: DirectoryContent) -> DirectoryBody:
    """Ответ Directory."""
    head = content.head
    return DirectoryBody(name=head.name.value, revision=head.revision, changed_at=head.changed_at,
                         items=[dict(item) for item in content.items])  # fmt: skip
