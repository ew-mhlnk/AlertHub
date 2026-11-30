"""SequenceTracker (5.3; AGENTS 4, пп. 3, 19): первое сообщение, следующее, пропуск, опоздание, сброс счётчика."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from alert_hub.application.use_cases.sequence_tracker import SequenceTracker, SequenceVerdict
from alert_hub.domain.models.telemetry import SeqRange, TelemetryKind, TelemetryMessage
from alert_hub.domain.models.unit import UnitSequence

T0 = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
TRACKER = SequenceTracker(reset_tolerance=timedelta(seconds=300))


def _message(seq: int, recorded_at: datetime) -> TelemetryMessage:
    return TelemetryMessage(uuid4(), "U1", seq, recorded_at, recorded_at, TelemetryKind.TEMPERATURE, ("t1",))


def _known(last_seq: int, recorded_at: datetime = T0, epoch: int = 0) -> UnitSequence:
    return UnitSequence("U1", epoch=epoch, last_seq=last_seq, last_recorded_at=recorded_at)


def test_first_message_sets_baseline_without_gap() -> None:
    decision = TRACKER.execute(None, _message(500, T0))
    assert decision.verdict is SequenceVerdict.FIRST_CONTACT
    assert decision.sequence == _known(500)
    assert decision.gap is None


def test_next_seq_advances_counter() -> None:
    decision = TRACKER.execute(_known(102), _message(103, T0 + timedelta(seconds=30)))
    assert decision.verdict is SequenceVerdict.NEXT
    assert decision.sequence == _known(103, T0 + timedelta(seconds=30))


def test_skipped_seq_gives_gap_like_in_spec_diagram() -> None:
    # Диаграмма 5: последний 102, пришёл 105 — дозапрос 103–104.
    decision = TRACKER.execute(_known(102), _message(105, T0 + timedelta(seconds=90)))
    assert decision.verdict is SequenceVerdict.GAP
    assert decision.gap == SeqRange(103, 104)
    assert decision.gap.size == 2
    assert decision.sequence.last_seq == 105


def test_late_message_does_not_move_counter() -> None:
    current = _known(105, T0)
    decision = TRACKER.execute(current, _message(103, T0 - timedelta(seconds=60)))
    assert decision.verdict is SequenceVerdict.OLD
    assert decision.sequence == current


def test_smaller_seq_with_much_newer_time_is_reset() -> None:
    decision = TRACKER.execute(_known(9000, T0, epoch=2), _message(1, T0 + timedelta(seconds=301)))
    assert decision.verdict is SequenceVerdict.RESET
    assert decision.sequence == _known(1, T0 + timedelta(seconds=301), epoch=3)


def test_smaller_seq_within_tolerance_is_not_reset() -> None:
    # Граница: ровно seq_reset_tolerance — ещё не сброс (нужно «больше чем»).
    decision = TRACKER.execute(_known(9000, T0), _message(1, T0 + timedelta(seconds=300)))
    assert decision.verdict is SequenceVerdict.OLD


def test_counter_time_never_goes_back() -> None:
    # Сообщение с бо́льшим seq, но более старым временем (часы трекера) не откатывает last_recorded_at.
    decision = TRACKER.execute(_known(10, T0), _message(11, T0 - timedelta(minutes=1)))
    assert decision.sequence.last_recorded_at == T0
