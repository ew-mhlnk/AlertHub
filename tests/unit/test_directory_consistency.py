"""Содержимое справочников проверяется при сохранении, а не при отправке или срабатывании (FR-11; AGENTS 4, п. 22)."""

from typing import Any

import pytest

from alert_hub.domain.directories.consistency import consistency_problems
from alert_hub.domain.directories.names import DirectoryName

SHIFT = {"weekdays": [1, 2, 3], "from": "08:00", "to": "20:00"}


def _template(body: str, subject: str | None = None) -> dict[str, Any]:
    return {"channel": "mail", "subject": subject, "body": body}


def _duty(schedule: dict[str, Any] | None) -> dict[str, Any]:
    return {"role": "dispatcher", "employee_id": "e", "duty_schedule": schedule}


def test_good_records_pass() -> None:
    templates = [_template("{alert_title}: {reaction_url} {{как есть}}"), _template("Сводка", "{alert_count}")]
    duties = [_duty(None), _duty({"timezone": "Europe/Minsk", "shifts": [SHIFT]})]
    dedup = "{type_code}:trip:{trip_id} || {type_code}:unit:{unit_id}"
    assert consistency_problems(DirectoryName.NOTIFICATION_TEMPLATES, templates) == []
    assert consistency_problems(DirectoryName.ROLE_ASSIGNMENTS, duties) == []
    assert consistency_problems(DirectoryName.ALERT_TYPES, [{"code": "X", "dedup_template": dedup}]) == []


@pytest.mark.parametrize("text", ["{employee_phone}", "{alert_title.__class__}", "{unclosed", "{alert_title!r}", "{}"])
def test_bad_template_is_reported_with_record_and_field(text: str) -> None:
    items = [_template("ок"), _template(text), _template("ок", subject=text)]
    problems = consistency_problems(DirectoryName.NOTIFICATION_TEMPLATES, items)
    assert [problem.split(":")[0] for problem in problems] == ["Запись 1, body", "Запись 2, subject"]


@pytest.mark.parametrize(
    "schedule",
    [
        {},
        {"timezone": "Europe/Atlantis", "shifts": [SHIFT]},
        {"timezone": "Europe", "shifts": [SHIFT]},
        {"timezone": "../etc/passwd", "shifts": [SHIFT]},
        {"timezone": "Europe/Minsk", "shifts": []},
        {"timezone": "Europe/Minsk", "shifts": [{**SHIFT, "to": "08:00"}]},
        {"timezone": "Europe/Minsk", "shifts": [{**SHIFT, "weekdays": [8]}]},
        {"timezone": "Europe/Minsk", "shifts": [{**SHIFT, "from": "25:00"}]},
        {"timezone": "Europe/Minsk", "shifts": [{**SHIFT, "from": "08:00+03:00"}]},
    ],
)
def test_bad_duty_schedule_is_reported(schedule: dict[str, Any]) -> None:
    [problem] = consistency_problems(DirectoryName.ROLE_ASSIGNMENTS, [_duty(None), _duty(schedule)])
    assert problem.startswith("Запись 1, duty_schedule:")


@pytest.mark.parametrize(
    "template",
    [
        "{type_code}:{phone}",
        "{type_code.__class__}",
        "{type_code",
        "{type_code} || ",
        "{type_code!r}",
        "x:{}",
        "{unit_id:>9}",
    ],
)
def test_bad_dedup_template_is_reported(template: str) -> None:
    [problem] = consistency_problems(DirectoryName.ALERT_TYPES, [{"code": "FR-2", "dedup_template": template}])
    assert problem.startswith("Запись 0 (FR-2), dedup_template:")
