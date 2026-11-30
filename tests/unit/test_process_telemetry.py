"""Сценарий ProcessTelemetry (5.2, 5.3; NFR-1, NFR-2; AGENTS 4, пп. 18, 25): дедуп, пропуски, DLQ, LastSeen."""

import json
from datetime import timedelta

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.application.use_cases.process_telemetry import (
    IngestionOutcome,
    ProcessTelemetry,
    ProcessTelemetryDependencies,
)
from helpers.contracts import CONTRACTS_DIR
from helpers.ingestion_fakes import NOW, FakeLastSeenCache, FixedClock, FixedParameters, InMemoryIngestion
from helpers.telemetry_messages import temperature, with_field

PARSER = JsonSchemaTelemetryParser(PftContract(CONTRACTS_DIR))
T0 = NOW - timedelta(minutes=10)


def _use_case(store: InMemoryIngestion, cache: FakeLastSeenCache | None = None) -> ProcessTelemetry:
    dependencies = ProcessTelemetryDependencies(
        unit_of_work=store.unit_of_work,
        parser=PARSER,
        parameters=FixedParameters(),
        last_seen_cache=cache or FakeLastSeenCache(),
        clock=FixedClock(),
    )
    return ProcessTelemetry(dependencies)


async def test_new_message_is_accepted_and_committed() -> None:
    store, cache = InMemoryIngestion(), FakeLastSeenCache()
    outcome = await _use_case(store, cache).execute(temperature("U1", 1, T0))
    assert outcome is IngestionOutcome.ACCEPTED
    assert store.commits == 1
    assert store.sequences["U1"].last_seq == 1
    assert {record.sensor for record in cache.records} == {"tracker", "t1", "t2"}


async def test_duplicate_is_acknowledged_without_side_effects() -> None:
    store = InMemoryIngestion()
    raw = temperature("U1", 1, T0)
    use_case = _use_case(store)
    await use_case.execute(raw)
    assert await use_case.execute(raw) is IngestionOutcome.DUPLICATE
    assert store.commits == 1
    assert len(store.processed) == 1


async def test_same_message_from_rest_after_broker_is_duplicate() -> None:
    store = InMemoryIngestion()
    raw = temperature("U1", 1, T0)
    use_case = _use_case(store)
    await use_case.execute(raw)
    from_rest = RawTelemetry(raw.routing_key, raw.body, TelemetryOrigin.REST)
    assert await use_case.execute(from_rest) is IngestionOutcome.DUPLICATE


async def test_gap_schedules_recovery_in_the_same_transaction() -> None:
    store = InMemoryIngestion()
    use_case = _use_case(store)
    await use_case.execute(temperature("U1", 102, T0))
    await use_case.execute(temperature("U1", 105, T0 + timedelta(seconds=90)))
    jobs = store.jobs_of(JobKind.GAP_RECOVERY)
    assert len(jobs) == 1
    assert dict(jobs[0].job.arguments) == {"unit_id": "U1", "first_seq": "103", "last_seq": "104"}
    assert jobs[0].job.run_at == NOW


async def test_invalid_message_is_recorded_for_dlq() -> None:
    store = InMemoryIngestion()
    raw = with_field(temperature("U1", 1, T0), "seq", -5)
    assert await _use_case(store).execute(raw) is IngestionOutcome.REJECTED
    assert len(store.dead_letters) == 1
    dead_letter = store.dead_letters[0]
    assert (dead_letter.source, dead_letter.routing_key, dead_letter.body) == ("pft", raw.routing_key, raw.body)
    assert dead_letter.message_id == json.loads(raw.body)["message_id"]
    assert store.processed == set()


async def test_device_clock_in_future_is_accepted_but_last_seen_not_moved() -> None:
    store, cache = InMemoryIngestion(), FakeLastSeenCache()
    raw = with_field(temperature("U1", 1, T0), "recorded_at", "2026-11-30T13:00:00.000000Z")
    assert await _use_case(store, cache).execute(raw) is IngestionOutcome.ACCEPTED
    assert store.sequences["U1"].last_seq == 1
    assert cache.records == []


async def test_redis_failure_does_not_lose_message() -> None:
    store = InMemoryIngestion()
    outcome = await _use_case(store, FakeLastSeenCache(broken=True)).execute(temperature("U1", 1, T0))
    assert outcome is IngestionOutcome.ACCEPTED
    assert store.commits == 1
