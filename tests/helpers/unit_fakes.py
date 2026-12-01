"""UnitRepository в памяти для модульных тестов приёма данных."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from alert_hub.domain.models.unit import Unit, UnitSequence

if TYPE_CHECKING:
    from helpers.ingestion_fakes import InMemoryIngestion


class FakeUnits:
    """UnitRepository в памяти."""

    def __init__(self, store: "InMemoryIngestion") -> None:
        self.store = store

    async def get(self, unit_id: str) -> Unit | None:
        return self.store.units.get(unit_id)

    async def lock(self, unit_id: str) -> None:
        self.store.units.setdefault(unit_id, Unit(unit_id, None, None, False, None))

    async def get_sequence(self, unit_id: str) -> UnitSequence | None:
        return self.store.sequences.get(unit_id)

    async def known_last_seqs(self) -> Mapping[str, int]:
        return {unit_id: sequence.last_seq for unit_id, sequence in self.store.sequences.items()}

    async def save_sequence(self, sequence: UnitSequence) -> None:
        self.store.sequences[sequence.unit_id] = sequence

    async def find_by_trailer(self, tms_trailer_id: str, plate: str | None) -> str | None:
        """Как в БД: сначала явное сопоставление прицепа, затем госномер из реестра PFT."""
        explicit = self.store.rules.trailer_units.get(tms_trailer_id)
        if explicit is not None or plate is None:
            return explicit
        return next((unit.unit_id for unit in self.store.units.values() if unit.plate == plate), None)

    async def register(self, unit_id: str, plate: str | None) -> bool:
        is_new = unit_id not in self.store.units
        self.store.units[unit_id] = Unit(unit_id, plate, None, False, None)
        return is_new
