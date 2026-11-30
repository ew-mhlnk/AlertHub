"""Данные приёмки этапа 4 в настоящей БД: тип с лестницей «водитель → менеджер», рейс, алерт и запросы к журналам."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import asyncpg
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.domain.alerts.factory import NewAlert

SLA = timedelta(minutes=15)


@dataclass(frozen=True)
class Ladder:
    """Тип алерта и адреса водителя и менеджера рейса."""

    code: str
    trip_id: UUID
    driver: str
    manager: str


class ShiftedClock:
    """Часы приложения, сдвинутые назад: алерт «открыли» shift назад."""

    def __init__(self, shift: timedelta) -> None:
        self.shift = shift

    def now(self) -> datetime:
        return datetime.now(UTC) - self.shift


async def employee(owner: asyncpg.Connection, email: str) -> UUID:
    return await owner.fetchval(  # type: ignore[no-any-return]
        "INSERT INTO employees (tabn_hash, full_name, email) VALUES ($1, 'Сотрудник', $2) RETURNING id",
        f"hash-{uuid4().hex}", email,
    )  # fmt: skip


async def create_ladder(owner: asyncpg.Connection) -> Ladder:
    """Тип с матрицей из ТЗ (FR-41): 0 — водитель, 15 минут; 1 — менеджер. Оба — ответственные рейса."""
    code, suffix = f"ESC-{uuid4().hex[:6]}", uuid4().hex[:6]
    await owner.execute(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings) "
        "VALUES ($1, 'Приёмка этапа 4', 'high', 0, 0, 'all_required', true, 'escalate_normally', "
        "'{type_code}:unit:{unit_id}', 0, '{}')",
        code,
    )
    for level, role in ((0, "driver"), (1, "manager")):
        await owner.execute(
            "INSERT INTO recipient_rules (alert_type_code, level, role, sla_sec, reaction_required, channels) "
            "VALUES ($1, $2, $3, $4, true, ARRAY['mail'])",
            code, level, role, int(SLA.total_seconds()),
        )  # fmt: skip
    trip_id = await owner.fetchval(
        "INSERT INTO trips (tms_trip_id, status, planned_start, snapshot_version) "
        "VALUES ($1, 'open', now(), now()) RETURNING id",
        f"KREIS-{suffix}",
    )
    ladder = Ladder(code, trip_id, f"driver-{suffix}@example.test", f"manager-{suffix}@example.test")
    for role, email in (("driver", ladder.driver), ("manager", ladder.manager)):
        employee_id = await employee(owner, email)
        await owner.execute(
            "INSERT INTO trip_responsibles (trip_id, employee_id, role) VALUES ($1, $2, $3)", trip_id, employee_id, role
        )
    return ladder


def unit_of_work_for(engine: AsyncEngine, worker: str) -> SqlIngestionUnitOfWork:
    return SqlIngestionUnitOfWork(engine, worker, timedelta(minutes=1))


async def open_ladder_alert(engine: AsyncEngine, ladder: Ladder, clock: ShiftedClock) -> UUID:
    async with unit_of_work_for(engine, "test-rules") as store:
        alert_type = await store.alert_types.get(ladder.code)
        assert alert_type is not None
        new_alert = NewAlert(alert_type, f"{ladder.code}:unit:U-ESC", clock.now(), await store.alert_types.revision(),
                             trip_id=ladder.trip_id)  # fmt: skip
        alert = await OpenAlert(clock, AssignRecipients(clock), RecordAlertEvent(clock)).execute(store, new_alert, ())
        await store.commit()
    return alert.id


async def assignment_levels(app: asyncpg.Connection, alert_id: UUID) -> list[tuple[int, str]]:
    rows = await app.fetch(
        "SELECT level, status FROM alert_assignments WHERE alert_id = $1 ORDER BY level, created_at", alert_id
    )
    return [(row["level"], row["status"]) for row in rows]


async def timer_statuses(app: asyncpg.Connection, alert_id: UUID) -> list[str]:
    rows = await app.fetch(
        "SELECT j.status FROM scheduled_jobs j JOIN alert_assignments a ON j.dedup_key = 'escalation:' || a.id "
        "WHERE a.alert_id = $1 AND j.kind = 'escalation' ORDER BY a.level, j.created_at",
        alert_id,
    )
    return [row["status"] for row in rows]


async def timer_attempts(app: asyncpg.Connection, alert_id: UUID) -> list[int]:
    rows = await app.fetch(
        "SELECT j.attempt FROM scheduled_jobs j JOIN alert_assignments a ON j.dedup_key = 'escalation:' || a.id "
        "WHERE a.alert_id = $1 AND j.kind = 'escalation' ORDER BY a.level",
        alert_id,
    )
    return [row["attempt"] for row in rows]
