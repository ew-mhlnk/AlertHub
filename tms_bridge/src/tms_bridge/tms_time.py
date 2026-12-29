"""Время TMS → формат контракта. TMS хранит местное время без пояса, Alert Hub принимает только UTC (NFR-6)."""

from datetime import UTC, datetime, tzinfo


def to_contract(moment: datetime) -> str:
    """2026-11-30T10:00:00.123456Z — формат utcDateTime из contracts/."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def local_to_contract(moment: datetime | None, zone: tzinfo) -> str | None:
    """Местная дата TMS в формате контракта. Пусто остаётся пустым."""
    return None if moment is None else to_contract(moment.replace(tzinfo=zone))
