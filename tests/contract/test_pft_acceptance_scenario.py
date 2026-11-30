"""Сценарий приёмки заглушки PFT (ТЗ 9, этап 1): сообщения по контракту, пропуски и дубли такие, как обещано."""

from collections import Counter
from datetime import UTC, datetime

from helpers.contracts import errors, validator_for_routing_key
from pft_mock.scenario import AcceptanceSettings, build_acceptance_plan

SCHEMA = "pft-telemetry.schema.json"
STARTED_AT = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)


def _seq(item: tuple[str, dict[str, object]]) -> int:
    return int(str(item[1]["seq"]))


def test_plan_has_1000_messages_20_skipped_and_10_duplicated() -> None:
    plan = build_acceptance_plan(AcceptanceSettings(), STARTED_AT)
    assert [_seq(item) for item in plan.all_messages] == list(range(1, 1001))
    assert len(set(plan.skipped_seqs)) == 20
    assert 1 not in plan.skipped_seqs  # первое сообщение задаёт точку отсчёта
    assert 1000 in plan.skipped_seqs  # «хвост» найдёт только сверка 5.4
    published = Counter(_seq(item) for item in plan.publish_order)
    assert set(published) == set(range(1, 1001)) - set(plan.skipped_seqs)
    assert sorted(seq for seq, times in published.items() if times == 2) == plan.duplicated_seqs
    assert len(plan.publish_order) == 990


def test_duplicate_is_the_same_message_published_later() -> None:
    plan = build_acceptance_plan(AcceptanceSettings(), STARTED_AT)
    seq = plan.duplicated_seqs[0]
    positions = [index for index, item in enumerate(plan.publish_order) if _seq(item) == seq]
    first, second = (plan.publish_order[index][1] for index in positions)
    assert first["message_id"] == second["message_id"]
    assert positions[0] < positions[1]


def test_all_scenario_messages_match_contract() -> None:
    plan = build_acceptance_plan(AcceptanceSettings(count=200, skip=5, duplicate=3), STARTED_AT)
    kinds = {routing_key for routing_key, _body in plan.all_messages}
    assert kinds == {"telemetry.reading.temperature", "telemetry.reading.reefer", "telemetry.event.door"}
    for routing_key, body in plan.all_messages:
        assert errors(validator_for_routing_key(SCHEMA, routing_key), body) == []
