"""PostgreSQL: алерты с оптимистичной блокировкой по version (ТЗ 6.1; AGENTS 4, п. 1; 9.2)."""

import json
from collections.abc import Sequence
from dataclasses import asdict, fields
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.alerts import AlertConcurrencyError
from alert_hub.domain.alerts.statuses import AlertStatus, Resolution
from alert_hub.domain.models.alert import Alert, CriteriaSnapshot
from alert_hub.domain.models.enums import Severity

_COLUMNS = (
    "id, type_code, dedup_key, severity, status, triggered_at, directory_revision, trip_id, unit_id, compartment, "
    "sensor, late, resolution, resolved_at, criteria_snapshot, version"
)
ALERT_COLUMNS = _COLUMNS
"""Колонки для чтения в других адаптерах (adapters/db/alert_queries.py)."""
_OPEN = "status NOT IN ('resolved', 'auto_resolved')"
_GET = text(f"SELECT {_COLUMNS} FROM alerts WHERE id = :id")
# Блокировка строки алерта: реакции, закрытие и запись доставки одного алерта идут по очереди (AGENTS 9.2).
_LOCK = text(f"SELECT {_COLUMNS} FROM alerts WHERE id = :id FOR UPDATE")
_FIND_OPEN = text(f"SELECT {_COLUMNS} FROM alerts WHERE dedup_key = :dedup_key AND {_OPEN}")
_FIND_LATEST = text(
    f"SELECT {_COLUMNS} FROM alerts WHERE dedup_key = :dedup_key ORDER BY triggered_at DESC, created_at DESC LIMIT 1"
)
_LIST_OPEN_BY_TRIP = text(f"SELECT {_COLUMNS} FROM alerts WHERE trip_id = :trip_id AND {_OPEN} ORDER BY triggered_at")
# Проверка молчания: последний алерт по трекеру и датчику — все открытые и закрытые после :since (FR-8…FR-10).
_LATEST_PER_UNIT = text(
    f"SELECT DISTINCT ON (type_code, unit_id, COALESCE(sensor, '')) {_COLUMNS} FROM alerts "
    f"WHERE type_code = ANY(:codes) AND unit_id IS NOT NULL AND ({_OPEN} OR triggered_at >= :since) "
    "ORDER BY type_code, unit_id, COALESCE(sensor, ''), triggered_at DESC, created_at DESC"
)
_INSERT = text(
    "INSERT INTO alerts (id, type_code, dedup_key, severity, status, triggered_at, directory_revision, trip_id, "
    "unit_id, compartment, sensor, late, resolution, resolved_at, criteria_snapshot, version) VALUES (:id, "
    ":type_code, :dedup_key, :severity, :status, :triggered_at, :directory_revision, :trip_id, :unit_id, "
    ":compartment, :sensor, :late, :resolution, :resolved_at, CAST(:criteria_snapshot AS jsonb), :version)"
)
_UPDATE = text(
    "UPDATE alerts SET status = :status, resolution = :resolution, resolved_at = :resolved_at, "
    "version = version + 1 WHERE id = :id AND version = :version RETURNING version"
)


class SqlAlerts:
    """Реализация AlertRepository. Статус в строке — кэш вычисленного по журналу (AGENTS 3, п. 7)."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def get(self, alert_id: UUID) -> Alert | None:
        """Алерт по id без блокировки."""
        row = (await self._connection.execute(_GET, {"id": alert_id})).first()
        return None if row is None else alert_from_row(row)

    async def lock(self, alert_id: UUID) -> Alert | None:
        """Алерт по id с блокировкой строки до конца транзакции (SELECT ... FOR UPDATE)."""
        row = (await self._connection.execute(_LOCK, {"id": alert_id})).first()
        return None if row is None else alert_from_row(row)

    async def find_open_by_dedup_key(self, dedup_key: str) -> Alert | None:
        """Открытый алерт с ключом (FR-14)."""
        row = (await self._connection.execute(_FIND_OPEN, {"dedup_key": dedup_key})).first()
        return None if row is None else alert_from_row(row)

    async def find_latest_by_dedup_key(self, dedup_key: str) -> Alert | None:
        """Последний алерт с ключом."""
        row = (await self._connection.execute(_FIND_LATEST, {"dedup_key": dedup_key})).first()
        return None if row is None else alert_from_row(row)

    async def list_open_by_trip(self, trip_id: UUID) -> Sequence[Alert]:
        """Открытые алерты рейса."""
        return [alert_from_row(row) for row in await self._connection.execute(_LIST_OPEN_BY_TRIP, {"trip_id": trip_id})]

    async def latest_per_unit(self, type_codes: Sequence[str], since: datetime) -> Sequence[Alert]:
        """Последний алерт каждого типа по трекеру и датчику (для проверки молчания)."""
        parameters = {"codes": list(type_codes), "since": since}
        return [alert_from_row(row) for row in await self._connection.execute(_LATEST_PER_UNIT, parameters)]

    async def add(self, alert: Alert) -> None:
        """Новый алерт. Второй открытый с тем же ключом не даст вставить частичный уникальный индекс."""
        await self._connection.execute(_INSERT, _parameters(alert))

    async def save(self, alert: Alert) -> Alert:
        """Сохраняет статус и закрытие; чужое изменение между чтением и записью — AlertConcurrencyError."""
        row = (
            await self._connection.execute(
                _UPDATE,
                {
                    "id": alert.id,
                    "status": alert.status.value,
                    "resolution": alert.resolution.value if alert.resolution else None,
                    "resolved_at": alert.resolved_at,
                    "version": alert.version,
                },
            )
        ).first()
        if row is None:
            raise AlertConcurrencyError(f"Алерт {alert.id} изменён параллельно")
        alert.version = row.version
        return alert


def _parameters(alert: Alert) -> dict[str, Any]:
    return {
        "id": alert.id,
        "type_code": alert.type_code,
        "dedup_key": alert.dedup_key,
        "severity": alert.severity.value,
        "status": alert.status.value,
        "triggered_at": alert.triggered_at,
        "directory_revision": alert.directory_revision,
        "trip_id": alert.trip_id,
        "unit_id": alert.unit_id,
        "compartment": alert.compartment,
        "sensor": alert.sensor,
        "late": alert.late,
        "resolution": alert.resolution.value if alert.resolution else None,
        "resolved_at": alert.resolved_at,
        "criteria_snapshot": json.dumps(asdict(alert.criteria_snapshot)),
        "version": alert.version,
    }


def alert_from_row(row: Row[Any]) -> Alert:
    return Alert(
        id=row.id,
        type_code=row.type_code,
        dedup_key=row.dedup_key,
        severity=Severity(row.severity),
        status=AlertStatus(row.status),
        triggered_at=row.triggered_at,
        directory_revision=row.directory_revision,
        trip_id=row.trip_id,
        unit_id=row.unit_id,
        compartment=row.compartment,
        sensor=row.sensor,
        late=row.late,
        resolution=Resolution(row.resolution) if row.resolution else None,
        resolved_at=row.resolved_at,
        criteria_snapshot=_criteria(row.criteria_snapshot),
        version=row.version,
    )


def _criteria(raw: object) -> CriteriaSnapshot:
    stored = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(stored, dict):
        return CriteriaSnapshot()
    # Неизвестные ключи (от будущих версий) пропускаем, а не падаем на чтении старого алерта.
    known = {item.name for item in fields(CriteriaSnapshot)}
    return CriteriaSnapshot(**{key: value for key, value in stored.items() if key in known})
