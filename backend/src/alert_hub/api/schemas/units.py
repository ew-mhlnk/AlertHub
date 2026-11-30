"""HTTP-схемы режима обслуживания трекера (contracts/openapi.yaml: MaintenanceRequest, UnitMaintenance; FR-16)."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from alert_hub.api.schemas.utc_time import UtcDateTime


class MaintenanceRequestBody(BaseModel):
    """Включить или снять режим. Время — только с часовым поясом: без него нельзя понять момент (NFR-6)."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool
    reason: Annotated[str, Field(min_length=3, max_length=2000)]
    until: AwareDatetime | None = None


class UnitMaintenanceBody(BaseModel):
    """Текущее состояние режима обслуживания трекера."""

    unit_id: str
    maintenance_mode: bool
    maintenance_until: UtcDateTime | None
