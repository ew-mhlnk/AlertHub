"""REST-клиент PFT на httpx: реестр, сверка seq, дозапрос пропусков (ТЗ 5.1 п. 6, 5.3, 5.4; AGENTS 9.3)."""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.application.ports.pft import PftUnavailableError, PftUnit, PftUnitState, TelemetryPage
from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin


def build_http_client(base_url: str, timeout_sec: float) -> httpx.AsyncClient:
    """Клиент с явными таймаутами и ограниченным пулом соединений (AGENTS 9.3)."""
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=httpx.Timeout(timeout_sec, connect=min(timeout_sec, 3.0)),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
    )


class HttpPftClient:
    """Реализация PftClient. Ответы проверяются по restXxxResponse из контракта PFT."""

    def __init__(self, http: httpx.AsyncClient, contract: PftContract) -> None:
        self._http = http
        self._contract = contract

    async def list_units(self) -> Sequence[PftUnit]:
        """GET /units."""
        document = await self._get("/units", {}, "restUnitsResponse")
        return [PftUnit(unit_id=item["unit_id"], plate=item.get("plate")) for item in document["items"]]

    async def units_state(self) -> Sequence[PftUnitState]:
        """GET /units/state."""
        document = await self._get("/units/state", {}, "restUnitsStateResponse")
        return [
            PftUnitState(
                unit_id=item["unit_id"],
                last_seq=item["last_seq"],
                last_recorded_at=_optional_time(item.get("last_recorded_at")),
            )
            for item in document["items"]
        ]

    async def telemetry_since(self, unit_id: str, from_seq: int, limit: int) -> TelemetryPage:
        """GET /units/{id}/telemetry?from_seq=&limit=. Сообщения отдаются сырыми: их проверит Ingestion."""
        path = f"/units/{quote(unit_id, safe='')}/telemetry"
        document = await self._get(path, {"from_seq": from_seq, "limit": limit}, "restTelemetryResponse")
        items = [
            RawTelemetry(
                routing_key=item["routing_key"],
                body=json.dumps(item["message"], ensure_ascii=False).encode(),
                origin=TelemetryOrigin.REST,
            )
            for item in document["items"]
        ]
        return TelemetryPage(items=items, next_from_seq=document.get("next_from_seq"))

    async def _get(self, path: str, params: dict[str, int], definition: str) -> dict[str, Any]:
        try:
            response = await self._http.get(path, params=params)
            response.raise_for_status()
            document = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise PftUnavailableError(f"PFT {path}: {type(error).__name__}") from error
        if not isinstance(document, dict) or not self._contract.validator_for(definition).is_valid(document):
            raise PftUnavailableError(f"PFT {path}: ответ не соответствует {definition}")
        return document


def _optional_time(value: object) -> datetime | None:
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    return None
