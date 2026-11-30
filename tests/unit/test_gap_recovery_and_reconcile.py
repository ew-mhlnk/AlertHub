"""GapRecovery (5.3) и Reconciler (5.4; AGENTS 4, п. 19) на подделках PFT и БД."""

from datetime import timedelta
from uuid import uuid4

import pytest

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.application.ports.pft import PftUnavailableError, PftUnit, PftUnitState, TelemetryPage
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind
from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.application.use_cases.process_telemetry import ProcessTelemetry, ProcessTelemetryDependencies
from alert_hub.application.use_cases.reconcile_units_state import ReconcileDependencies, ReconcileUnitsState
from alert_hub.application.use_cases.recover_gap import RecoverGap
from alert_hub.application.use_cases.sync_units_registry import SyncUnitsRegistry, SyncUnitsRegistryDependencies
from alert_hub.domain.models.unit import UnitSequence
from helpers.contracts import CONTRACTS_DIR
from helpers.ingestion_fakes import NOW, FakeLastSeenCache, FakePft, FixedClock, FixedParameters, InMemoryIngestion
from helpers.telemetry_messages import temperature

T0 = NOW - timedelta(minutes=10)


def _job(kind: JobKind, **arguments: str) -> ClaimedJob:
    return ClaimedJob(uuid4(), kind, NOW, attempt=1, max_attempts=3, arguments=arguments)


def _process(store: InMemoryIngestion) -> ProcessTelemetry:
    parser = JsonSchemaTelemetryParser(PftContract(CONTRACTS_DIR))
    return ProcessTelemetry(
        ProcessTelemetryDependencies(store.unit_of_work, parser, FixedParameters(), FakeLastSeenCache(), FixedClock())
    )


def _rest(seq: int) -> RawTelemetry:
    return temperature("U1", seq, T0 + timedelta(seconds=seq), TelemetryOrigin.REST)


async def test_gap_is_fetched_page_by_page_and_processed() -> None:
    store = InMemoryIngestion()
    pft = FakePft(
        pages={
            103: TelemetryPage(items=[_rest(103), _rest(104)], next_from_seq=105),
            105: TelemetryPage(items=[_rest(105)], next_from_seq=None),
        }
    )
    recover = RecoverGap(pft, _process(store), page_size=2)
    assert await recover.execute(_job(JobKind.GAP_RECOVERY, unit_id="U1", first_seq="103", last_seq="105")) is None
    assert pft.calls == [("U1", 103, 2), ("U1", 105, 1)]
    assert len(store.processed) == 3


async def test_gap_recovery_propagates_pft_outage_for_retry() -> None:
    pft = FakePft(error=PftUnavailableError("down"))
    recover = RecoverGap(pft, _process(InMemoryIngestion()), page_size=100)
    with pytest.raises(PftUnavailableError):
        await recover.execute(_job(JobKind.GAP_RECOVERY, unit_id="U1", first_seq="1", last_seq="2"))


def _reconciler(store: InMemoryIngestion, pft: FakePft) -> ReconcileUnitsState:
    return ReconcileUnitsState(ReconcileDependencies(store.unit_of_work, pft, FixedParameters(), FixedClock()))


async def _known_unit(store: InMemoryIngestion, last_seq: int) -> None:
    await store.unit_of_work().units.lock("U1")
    store.sequences["U1"] = UnitSequence("U1", epoch=0, last_seq=last_seq, last_recorded_at=T0)


async def test_reconcile_schedules_tail_that_seq_cannot_see() -> None:
    store = InMemoryIngestion()
    await _known_unit(store, last_seq=999)
    pft = FakePft(states=[PftUnitState("U1", last_seq=1000, last_recorded_at=T0 + timedelta(seconds=1))])
    follow_up = await _reconciler(store, pft).execute(_job(JobKind.RECONCILE, scope="units_state"))
    gaps = store.jobs_of(JobKind.GAP_RECOVERY)
    assert [dict(stored.job.arguments) for stored in gaps] == [
        {"unit_id": "U1", "first_seq": "1000", "last_seq": "1000"}
    ]
    assert store.sequences["U1"].last_seq == 1000
    assert follow_up is not None
    assert follow_up.run_at == NOW + timedelta(minutes=5)
    assert follow_up.dedup_key == "reconcile:units_state"


async def test_reconcile_detects_counter_reset() -> None:
    store = InMemoryIngestion()
    await _known_unit(store, last_seq=5000)
    pft = FakePft(states=[PftUnitState("U1", last_seq=3, last_recorded_at=NOW)])
    await _reconciler(store, pft).execute(_job(JobKind.RECONCILE, scope="units_state"))
    assert store.sequences["U1"] == UnitSequence("U1", epoch=1, last_seq=3, last_recorded_at=NOW)
    assert store.jobs_of(JobKind.GAP_RECOVERY) == []


async def test_reconcile_skips_units_that_never_wrote_and_equal_ones() -> None:
    store = InMemoryIngestion()
    await _known_unit(store, last_seq=10)
    pft = FakePft(states=[PftUnitState("U1", 10, None), PftUnitState("NEW", 50, None)])
    await _reconciler(store, pft).execute(_job(JobKind.RECONCILE, scope="units_state"))
    assert store.jobs == []
    assert "NEW" not in store.sequences


async def test_registry_sync_adds_new_units_and_plans_next_hour() -> None:
    store = InMemoryIngestion()
    await store.unit_of_work().units.register("U1", "OLD")
    pft = FakePft(units=[PftUnit("U1", "AA1234-7"), PftUnit("U2", None)])
    sync = SyncUnitsRegistry(SyncUnitsRegistryDependencies(store.unit_of_work, pft, FixedParameters(), FixedClock()))
    follow_up = await sync.execute(_job(JobKind.RECONCILE, scope="units_registry"))
    assert set(store.units) == {"U1", "U2"}
    assert store.units["U1"].plate == "AA1234-7"
    assert follow_up is not None
    assert follow_up.run_at == NOW + timedelta(hours=1)
