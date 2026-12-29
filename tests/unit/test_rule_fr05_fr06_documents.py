"""FR-5 «документ просрочен» и FR-6 «документ истекает» (ТЗ 4.1, 5.8; NFR-10): срабатывание, несрабатывание, граница.

Гистерезиса и опоздавших данных у документов нет: срок — дата, а не поток показаний. Вместо них проверяются
дата проверки в часовом поясе TMS и срок предупреждения из справочника, когда TMS его не прислала.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from alert_hub.domain.models.document import DocumentRecord, DocumentType, ProblemKind, SubjectKind
from alert_hub.domain.rules.document_check import (
    PROBLEM_TYPE_CODES,
    WarnDaysPolicy,
    check_date_for,
    checked_records,
    crew_key,
    describe_problems,
    find_document_problems,
    next_daily_run,
    problems_of_kind,
)
from alert_hub.domain.rules.fr05_document_expired import is_document_expired
from alert_hub.domain.rules.fr06_document_expiring import is_document_expiring

TODAY = date(2026, 11, 30)
MINSK = ZoneInfo("Europe/Minsk")
POLICY = WarnDaysPolicy(default_days=14, by_type={"MED": 30})


def _record(valid_until: date, warn_days: int | None = 10, document_type: str = "INSURANCE") -> DocumentRecord:
    return DocumentRecord(SubjectKind.TRAILER, "4001", document_type, valid_until, warn_days)


@pytest.mark.parametrize(
    ("valid_until", "expired"),
    [
        (TODAY - timedelta(days=30), True),
        (TODAY - timedelta(days=1), True),  # вчера был последний день — уже просрочен
        (TODAY, False),  # граница: сегодня ещё действует
        (TODAY + timedelta(days=1), False),
    ],
)
def test_fr05_expired_only_after_last_valid_day(valid_until: date, expired: bool) -> None:
    assert is_document_expired(_record(valid_until), TODAY) is expired


@pytest.mark.parametrize(
    ("days_left", "warn_days", "expiring"),
    [
        (0, 10, True),  # последний день действия
        (9, 10, True),
        (10, 10, True),  # граница включительно: «в ближайшие 10 дней»
        (11, 10, False),
        (0, 0, True),  # warn_days = 0 — предупреждение только в последний день
        (1, 0, False),
        (200, 30, False),
    ],
)
def test_fr06_expiring_within_warn_days(days_left: int, warn_days: int, expiring: bool) -> None:
    assert is_document_expiring(_record(TODAY + timedelta(days=days_left)), TODAY, warn_days) is expiring


def test_fr06_never_fires_for_expired_document() -> None:
    # Одна проблема на документ: просроченный — это FR-5, а не FR-6.
    assert is_document_expiring(_record(TODAY - timedelta(days=1)), TODAY, 10) is False


def test_warn_days_from_tms_win_over_directory() -> None:
    assert POLICY.warn_days_for(_record(TODAY, warn_days=3, document_type="MED")) == 3
    assert POLICY.warn_days_for(_record(TODAY, warn_days=None, document_type="MED")) == 30  # дата TSOTR
    assert POLICY.warn_days_for(_record(TODAY, warn_days=None, document_type="VIEZD")) == 14  # нет в справочнике


def test_renewed_document_hides_the_old_one() -> None:
    # Страховку продлили, а старую в архив не убрали: решает новая (D-21).
    old, new = _record(TODAY - timedelta(days=5)), _record(TODAY + timedelta(days=300))
    assert find_document_problems([old, new], TODAY, POLICY) == ()
    assert find_document_problems([new, old], TODAY, POLICY) == ()
    [problem] = find_document_problems([old, _record(TODAY - timedelta(days=1))], TODAY, POLICY)
    assert problem.record.valid_until == TODAY - timedelta(days=1)


def test_document_must_last_until_planned_end() -> None:
    now = datetime(2026, 11, 30, 9, tzinfo=UTC)
    planned_end = datetime(2026, 12, 9, 22, tzinfo=UTC)  # по Минску уже 10 декабря
    assert check_date_for(now, MINSK, planned_end=planned_end) == date(2026, 12, 10)
    assert check_date_for(now, MINSK, planned_end=now - timedelta(days=3)) == TODAY  # рейс задержался


def test_problems_are_classified_and_sorted() -> None:
    records = [
        DocumentRecord(SubjectKind.TRAILER, "4001", "INSURANCE", TODAY - timedelta(days=1), 10),
        DocumentRecord(SubjectKind.DRIVER, "1042", "MED", TODAY + timedelta(days=20), None),  # 30 дней по справочнику
        DocumentRecord(SubjectKind.TRACTOR, "3001", "INSURANCE", TODAY + timedelta(days=5), 10),
        DocumentRecord(SubjectKind.TRACTOR, "3001", "TECH", TODAY + timedelta(days=90), 10),  # в порядке
    ]
    problems = find_document_problems(records, TODAY, POLICY)
    assert [(problem.record.subject_kind, problem.kind) for problem in problems] == [
        (SubjectKind.DRIVER, ProblemKind.EXPIRING),
        (SubjectKind.TRACTOR, ProblemKind.EXPIRING),
        (SubjectKind.TRAILER, ProblemKind.EXPIRED),
    ]
    expired = problems_of_kind(problems, ProblemKind.EXPIRED)
    assert describe_problems(expired) == "trailer 4001 INSURANCE до 2026-11-29"
    assert PROBLEM_TYPE_CODES[ProblemKind.EXPIRED] == "FR-5"
    assert PROBLEM_TYPE_CODES[ProblemKind.EXPIRING] == "FR-6"


def test_no_documents_or_all_valid_gives_no_problems() -> None:
    assert find_document_problems([], TODAY, POLICY) == ()
    assert find_document_problems([_record(TODAY + timedelta(days=60))], TODAY, POLICY) == ()


def test_problem_description_does_not_depend_on_input_order() -> None:
    first = _record(TODAY - timedelta(days=2))
    second = DocumentRecord(SubjectKind.DRIVER, "1042", "MED", TODAY - timedelta(days=1))
    forward = describe_problems(find_document_problems([first, second], TODAY, POLICY))
    backward = describe_problems(find_document_problems([second, first], TODAY, POLICY))
    assert forward == backward


def test_check_date_is_local_tms_date_not_utc() -> None:
    # 22:30 UTC 30 ноября — в Минске уже 1 декабря: документ «до 30 ноября» уже просрочен.
    late_evening = datetime(2026, 11, 30, 22, 30, tzinfo=UTC)
    assert check_date_for(late_evening, MINSK) == date(2026, 12, 1)
    assert check_date_for(late_evening, UTC) == date(2026, 11, 30)


def test_check_date_uses_future_planned_start_but_never_the_past() -> None:
    now = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
    assert check_date_for(now, MINSK, now + timedelta(days=3)) == date(2026, 12, 3)
    assert check_date_for(now, MINSK, now - timedelta(days=3)) == date(2026, 11, 30)


def test_next_daily_run_is_next_local_hour_in_utc() -> None:
    morning = datetime(2026, 11, 30, 2, 0, tzinfo=UTC)  # 05:00 в Минске
    assert next_daily_run(morning, MINSK, 6) == datetime(2026, 11, 30, 3, 0, tzinfo=UTC)
    exactly = datetime(2026, 11, 30, 3, 0, tzinfo=UTC)  # ровно 06:00 — следующий запуск завтра
    assert next_daily_run(exactly, MINSK, 6) == datetime(2026, 12, 1, 3, 0, tzinfo=UTC)


def test_crew_key_marks_missing_participants() -> None:
    assert crew_key("1042", "3001", "4001") == "1042/3001/4001"
    assert crew_key("1042", None, "4001") == "1042/-/4001"


def test_switched_off_type_is_skipped_only_for_its_owner() -> None:
    # Выключили «Авто-каско» у прицепа: у тягача такой же документ проверяется дальше (D-23).
    records = [DocumentRecord(kind, "1", "Авто-каско", TODAY) for kind in (SubjectKind.TRACTOR, SubjectKind.TRAILER)]
    kept = checked_records(records, {DocumentType(SubjectKind.TRAILER, "Авто-каско")})
    assert [record.subject_kind for record in kept] == [SubjectKind.TRACTOR]
