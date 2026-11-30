"""FR-1c: заказ требует камеру, а она выключена или не передаёт данные (ТЗ 4.1, 4.1.1)."""

from collections.abc import Sequence
from uuid import UUID

from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.trip import TripLeg
from alert_hub.domain.rules.criteria import reefer_leg
from alert_hub.domain.rules.rule import Observation, RuleContext, Subject, Verdict

POWER_ON = "on"


class CameraPowerRule:
    """Камера заказа выключена, вся установка выключена или камеры нет в полном снимке установки.

    Полный снимок (reefer) перечисляет все камеры установки, поэтому отсутствие камеры заказа в нём —
    нарушение: так ловится «заказ указывает камеру, которой нет на установке» (4.1.1). Событие
    reefer_change сообщает об одной камере и об остальных ничего не говорит.
    """

    code = "FR-1c"
    signals = frozenset({Signal.UNIT_POWER, Signal.COMPARTMENT_POWER})
    requires_trip = True

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждой камеры заказа по каждому сообщению о питании."""
        leg = reefer_leg(context)
        if leg is None:
            return ()
        observations: list[Observation] = []
        for message_readings in _group_by_message(context.readings).values():
            observations.extend(_observe_message(leg, message_readings))
        return observations


def _group_by_message(readings: Sequence[Reading]) -> dict[UUID, list[Reading]]:
    groups: dict[UUID, list[Reading]] = {}
    for reading in readings:
        if reading.signal in (Signal.UNIT_POWER, Signal.COMPARTMENT_POWER):
            groups.setdefault(reading.message_id, []).append(reading)
    return groups


def _observe_message(leg: TripLeg, readings: list[Reading]) -> list[Observation]:
    required = {criteria.compartment for criteria in leg.criteria}
    by_compartment = {reading.compartment: reading for reading in readings if reading.compartment is not None}
    unit_power = next((reading for reading in readings if reading.signal is Signal.UNIT_POWER), None)
    observations = []
    for compartment in sorted(required):
        reading = by_compartment.get(compartment)
        if unit_power is None and reading is None:
            continue  # Событие про другую камеру: об этой камере ничего не известно.
        is_on = reading is not None and reading.state_value == POWER_ON
        if unit_power is not None and unit_power.state_value != POWER_ON:
            is_on = False
        evidence = reading if reading is not None else unit_power
        if evidence is None:
            continue
        verdict = Verdict.NORMAL if is_on else Verdict.VIOLATION
        observations.append(Observation(Subject(compartment=compartment), verdict, evidence))
    return observations
