"""Загрузка JSON Schema событий TmsBridge и валидаторы по routing key (ТЗ 5.7; AGENTS 4, пп. 13, 28)."""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

SCHEMA_FILE = "tms-events.schema.json"


class TmsContract:
    """contracts/tms-events.schema.json и готовые валидаторы. Схема читается один раз при старте."""

    def __init__(self, contracts_dir: Path) -> None:
        root: dict[str, Any] = json.loads((contracts_dir / SCHEMA_FILE).read_text(encoding="utf-8"))
        registry: Registry[Any] = Registry().with_resource(root["$id"], Resource.from_contents(root))
        self._by_routing_key: dict[str, Draft202012Validator] = {}
        for routing_key, pointer in root["x-routing-keys"].items():
            schema = {"$ref": f"{root['$id']}{pointer}"}
            self._by_routing_key[routing_key] = Draft202012Validator(
                schema, registry=registry, format_checker=FormatChecker()
            )

    def validator_for_routing_key(self, routing_key: str) -> Draft202012Validator | None:
        """Валидатор события или None для неизвестного routing key."""
        return self._by_routing_key.get(routing_key)
