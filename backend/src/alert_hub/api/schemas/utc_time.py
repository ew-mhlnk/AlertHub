"""Время в ответах API: RFC 3339 в UTC с суффиксом Z (NFR-6; contracts/openapi.yaml UtcDateTime)."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import PlainSerializer


def format_utc(value: datetime) -> str:
    """2026-11-30T10:42:52.123456Z — всегда UTC, без смещения +00:00."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


UtcDateTime = Annotated[datetime, PlainSerializer(format_utc, return_type=str)]
