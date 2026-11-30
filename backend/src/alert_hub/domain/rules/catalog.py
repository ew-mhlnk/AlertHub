"""Перечень правил этапа 2. Новое правило — новый файл с классом, строка здесь и запись в AlertType (3.3)."""

from alert_hub.domain.rules.fr01_temperature import TemperatureRule
from alert_hub.domain.rules.fr01a_setpoint import SetpointRule
from alert_hub.domain.rules.fr01b_mode import ReeferModeRule
from alert_hub.domain.rules.fr01c_camera_power import CameraPowerRule
from alert_hub.domain.rules.fr02_door import DoorRule
from alert_hub.domain.rules.fr03_panic_button import PanicButtonRule
from alert_hub.domain.rules.fr04_cargo_alarm import CargoAlarmRule
from alert_hub.domain.rules.rule import Rule


def default_rules() -> tuple[Rule, ...]:
    """Правила FR-1…FR-4. Правило работает, только если его тип есть в справочнике и активен (FR-11)."""
    return (
        TemperatureRule(),
        SetpointRule(),
        ReeferModeRule(),
        CameraPowerRule(),
        DoorRule(),
        PanicButtonRule(),
        CargoAlarmRule(),
    )
