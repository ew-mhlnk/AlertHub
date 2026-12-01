"""PostgreSQL как источник метрик (NFR-8; AGENTS 4, п. 32). Только чтение, по индексам миграции 0023.

Окна («за час», «за сутки», «за 5 минут») выбраны так, чтобы запрос был дешёвым при каждом опросе Prometheus,
а правило оповещения видело свежую картину, а не накопленное за всё время.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from alert_hub.application.ports.metrics import MetricSample

_DLQ = text("SELECT status, count(*) AS n FROM dlq_messages GROUP BY status")
_JOBS = text(
    "SELECT kind, count(*) FILTER (WHERE status = 'pending') AS pending, "
    "count(*) FILTER (WHERE status = 'failed') AS failed, "
    "coalesce(max(extract(epoch FROM now() - run_at)) FILTER (WHERE status = 'pending' AND run_at <= now()), 0) "
    "AS lag FROM scheduled_jobs WHERE status IN ('pending', 'failed') GROUP BY kind"
)
_GAPS = text(
    "SELECT coalesce(arguments->>'origin', 'stream') AS origin, status, count(*) AS n FROM scheduled_jobs "
    "WHERE kind = 'gap_recovery' AND created_at > now() - interval '1 day' GROUP BY 1, 2"
)
_ALERTS = text(
    "SELECT type_code, count(*) AS created, "
    "count(*) FILTER (WHERE status NOT IN ('resolved', 'auto_resolved')) AS open FROM alerts GROUP BY type_code"
)
_DELIVERIES = text(
    "SELECT channel, status, count(*) AS n FROM deliveries WHERE created_at > now() - interval '1 hour' "
    "GROUP BY channel, status"
)
_REACTION = text(
    "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM reacted_at - created_at)) AS p50, "
    "percentile_cont(0.9) WITHIN GROUP (ORDER BY extract(epoch FROM reacted_at - created_at)) AS p90 "
    "FROM alert_assignments WHERE reacted_at > now() - interval '1 day'"
)
_PROCESSING = text(
    "SELECT percentile_cont(0.99) WITHIN GROUP (ORDER BY extract(epoch FROM stored_at - received_at)) AS p99, "
    "count(*) AS n FROM telemetry_readings WHERE stored_at > now() - interval '5 minutes'"
)
_FRESHNESS = text(
    "SELECT extract(epoch FROM now() - (SELECT max(stored_at) FROM telemetry_readings)) AS reading_age, "
    "extract(epoch FROM now() - (SELECT max(last_heartbeat_at) FROM pft_link)) AS heartbeat_age"
)


class SqlMetrics:
    """Реализация MetricsSource для PostgreSQL."""

    source_name = "postgres"

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def collect(self) -> Sequence[MetricSample]:
        """Все метрики из БД одним соединением."""
        async with self._engine.connect() as connection:
            return [
                *await _labeled(connection, _DLQ, "alerthub_dlq_messages", ("status",)),
                *await _jobs(connection),
                *await _labeled(connection, _GAPS, "alerthub_gap_recoveries_last_day", ("origin", "status")),
                *await _alerts(connection),
                *await _labeled(connection, _DELIVERIES, "alerthub_deliveries_last_hour", ("channel", "status")),
                *await _reaction(connection),
                *await _processing(connection),
            ]


async def _labeled(connection: AsyncConnection, query: Any, name: str, labels: tuple[str, ...]) -> list[MetricSample]:
    rows = await connection.execute(query)
    return [
        MetricSample(name, float(row.n), tuple((label, str(getattr(row, label))) for label in labels)) for row in rows
    ]


async def _jobs(connection: AsyncConnection) -> list[MetricSample]:
    samples: list[MetricSample] = []
    for row in await connection.execute(_JOBS):
        kind = (("kind", row.kind),)
        samples += [
            MetricSample("alerthub_scheduled_jobs_pending", float(row.pending), kind),
            MetricSample("alerthub_scheduled_jobs_failed", float(row.failed), kind),
            MetricSample("alerthub_scheduled_jobs_lag_seconds", float(row.lag), kind),
        ]
    return samples


async def _alerts(connection: AsyncConnection) -> list[MetricSample]:
    samples: list[MetricSample] = []
    for row in await connection.execute(_ALERTS):
        type_code = (("type_code", row.type_code),)
        samples += [
            MetricSample("alerthub_alerts_created_total", float(row.created), type_code),
            MetricSample("alerthub_alerts_open", float(row.open), type_code),
        ]
    return samples


async def _reaction(connection: AsyncConnection) -> list[MetricSample]:
    row = (await connection.execute(_REACTION)).one()
    return [
        MetricSample("alerthub_reaction_time_seconds", float(value), (("quantile", quantile),))
        for quantile, value in (("0.5", row.p50), ("0.9", row.p90))
        if value is not None
    ]


async def _processing(connection: AsyncConnection) -> list[MetricSample]:
    delay = (await connection.execute(_PROCESSING)).one()
    fresh = (await connection.execute(_FRESHNESS)).one()
    samples = [MetricSample("alerthub_readings_stored_last_5m", float(delay.n))]
    if delay.p99 is not None:
        samples.append(MetricSample("alerthub_processing_delay_seconds", float(delay.p99), (("quantile", "0.99"),)))
    if fresh.reading_age is not None:
        samples.append(MetricSample("alerthub_last_reading_age_seconds", float(fresh.reading_age)))
    if fresh.heartbeat_age is not None:
        samples.append(MetricSample("alerthub_pft_heartbeat_age_seconds", float(fresh.heartbeat_age)))
    return samples
