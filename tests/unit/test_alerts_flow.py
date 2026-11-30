"""Показания PFT → правила → алерт, журнал, доказательства, TECH-* (ТЗ 9, этап 2; FR-13, FR-14, FR-17; NFR-10)."""

from uuid import uuid4

from alert_hub.application.ports.pft import TelemetryPage
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind
from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.application.use_cases.recover_gap import RecoverGap
from alert_hub.domain.alerts.statuses import AlertStatus
from helpers.ingestion_fakes import InMemoryIngestion
from helpers.pft_fakes import FakePft
from helpers.rules_builders import at, trip
from helpers.rules_stack import process_telemetry, rules_services
from helpers.telemetry_messages import door_event, envelope, temperature_values, trigger_event, with_field
from pft_mock.messages import Position

CREATED, REPEATED, AUTO_RESOLVED = "created", "violation_repeated", "auto_resolved"


def _store_with_trip() -> InMemoryIngestion:
    store = InMemoryIngestion()
    opened = trip()
    store.rules.trips[opened.tms_trip_id] = opened
    return store


async def _send(store: InMemoryIngestion, messages: list[RawTelemetry]) -> None:
    use_case = process_telemetry(store)
    for raw in messages:
        assert await use_case.execute(raw) is IngestionOutcome.ACCEPTED


def _twenty_minutes_out_of_range() -> list[RawTelemetry]:
    """Камера 1 (+2…+6 °C): норма, 20 минут +9 °C, снова норма; каждые 2 минуты."""

    def chamber_1(minute: int) -> float:
        return 9.0 if 10 <= minute < 30 else 4.0

    return [
        temperature_values(envelope(seq, at(minute)), {1: chamber_1(minute), 2: -18.0})
        for seq, minute in enumerate(range(0, 62, 2), start=1)
    ]


async def test_acceptance_twenty_minutes_out_of_range_gives_one_alert_closed_automatically() -> None:
    store = _store_with_trip()
    await _send(store, _twenty_minutes_out_of_range())
    assert [alert.type_code for alert in store.rules.alerts] == ["FR-1"]
    alert = store.rules.alerts[0]
    assert alert.status is AlertStatus.AUTO_RESOLVED
    assert (alert.compartment, alert.late) == (1, False)
    assert alert.triggered_at == at(20)  # N = 10 минут с первого показания вне диапазона
    assert alert.resolved_at == at(40)  # M = 10 минут подряд в норме с учётом гистерезиса
    assert store.rules.events_of(alert) == [CREATED, AUTO_RESOLVED]
    assert alert.criteria_snapshot.temp_max == 6
    evidence = [item.recorded_at for alert_id, item in store.rules.evidence if alert_id == alert.id]
    assert at(10) in evidence and at(40) in evidence


async def test_short_excursion_shorter_than_delay_gives_no_alert() -> None:
    store = _store_with_trip()
    values = {0: 4.0, 2: 9.0, 4: 9.0, 6: 9.0, 8: 4.0, 10: 4.0}
    await _send(store, [temperature_values(envelope(i, at(m)), {1: v}) for i, (m, v) in enumerate(values.items(), 1)])
    assert store.rules.alerts == []


async def test_readings_without_trip_do_not_raise_temperature_alert() -> None:
    store = InMemoryIngestion()
    await _send(store, _twenty_minutes_out_of_range())
    assert store.rules.alerts == []
    assert len(store.rules.readings) == 31 * 2


async def test_repeated_panic_button_is_written_to_open_alert_journal() -> None:
    store = _store_with_trip()
    states = ["triggered", "reset", "triggered"]
    await _send(store, [trigger_event("panic_button", envelope(i, at(i * 2)), s) for i, s in enumerate(states, 1)])
    [alert] = store.rules.alerts
    assert alert.type_code == "FR-3"
    assert alert.status is AlertStatus.CREATED  # FR-3 закрывают люди
    assert store.rules.events_of(alert) == [CREATED, REPEATED]


async def test_panic_button_without_trip_uses_unit_key() -> None:
    store = InMemoryIngestion()
    await _send(store, [trigger_event("cargo_alarm", envelope(1, at(0)), "triggered")])
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.dedup_key, alert.trip_id) == ("FR-4", "FR-4:unit:U1", None)


async def test_door_open_outside_geofence_raises_alert_and_inside_does_not() -> None:
    loading = Position(53.9006, 27.5590)
    store = _store_with_trip()
    await _send(
        store, [door_event(envelope(1, at(0), loading), "open"), door_event(envelope(2, at(2), loading), "closed")]
    )
    assert store.rules.alerts == []
    await _send(store, [door_event(envelope(3, at(4)), "open"), door_event(envelope(4, at(6)), "closed")])
    [alert] = store.rules.alerts
    assert alert.type_code == "FR-2"
    assert store.rules.events_of(alert) == [CREATED, AUTO_RESOLVED]


async def test_invalid_messages_open_one_tech_dlq_alert_with_repeats() -> None:
    store = InMemoryIngestion()
    use_case = process_telemetry(store)
    for seq in (1, 2):
        bad = with_field(temperature_values(envelope(seq, at(seq)), {1: 4.0}), "seq", -1)
        assert await use_case.execute(bad) is IngestionOutcome.REJECTED
    [alert] = store.rules.alerts
    assert alert.dedup_key == "TECH-DLQ:pft:telemetry.reading.temperature"
    assert store.rules.events_of(alert) == [CREATED, REPEATED]
    assert len(store.dead_letters) == 2


async def test_gap_that_pft_cannot_fill_opens_tech_gap() -> None:
    store = InMemoryIngestion()
    available = temperature_values(envelope(10, at(0)), {1: 4.0})
    from_rest = RawTelemetry(available.routing_key, available.body, TelemetryOrigin.REST)
    pft = FakePft(pages={10: TelemetryPage(items=[from_rest], next_from_seq=None)})
    recover = RecoverGap(pft, process_telemetry(store), 100, rules_services(store).report_gap)
    job = ClaimedJob(uuid4(), JobKind.GAP_RECOVERY, at(0), 1, 3, {"unit_id": "U1", "first_seq": "10", "last_seq": "12"})
    await recover.execute(job)
    [alert] = store.rules.alerts
    assert (alert.type_code, alert.dedup_key) == ("TECH-GAP", "TECH-GAP:unit:U1")
    [entry] = [item for item in store.rules.timeline if item.alert_id == alert.id]
    assert ("missing", "2") in entry.details


async def test_device_clock_far_in_future_does_not_run_rules() -> None:
    store = _store_with_trip()
    # Время устройства на 3 часа впереди времени приёма PFT: показание хранится, правила по нему не идут.
    raw = with_field(
        trigger_event("panic_button", envelope(1, at(0)), "triggered"), "recorded_at", "2026-11-30T13:00:00Z"
    )
    await _send(store, [raw])
    assert store.rules.alerts == []
