"""Время в формате контрактов: UTC с суффиксом Z."""

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Текущее время в UTC."""
    return datetime.now(UTC)


def to_contract_time(moment: datetime) -> str:
    """2026-11-30T10:00:00.123456Z — формат utcDateTime из contracts/."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
