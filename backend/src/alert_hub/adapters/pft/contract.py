"""Загрузка JSON Schema контракта PFT из contracts/ и валидаторы по routing key (ТЗ 5.2; AGENTS 4, п. 28)."""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

SCHEMA_FILE = "pft-telemetry.schema.json"


class PftContract:
    """contracts/pft-telemetry.schema.json и готовые валидаторы. Схема читается один раз при старте."""

    def __init__(self, contracts_dir: Path) -> None:
        self._root: dict[str, Any] = json.loads((contracts_dir / SCHEMA_FILE).read_text(encoding="utf-8"))
        self._registry: Registry[Any] = Registry().with_resource(self._root["$id"], Resource.from_contents(self._root))
        self._by_definition: dict[str, Draft202012Validator] = {}
        self._by_routing_key: dict[str, Draft202012Validator] = {}
        for routing_key, pointer in self._root["x-routing-keys"].items():
            self._by_routing_key[routing_key] = self.validator_for(pointer.removeprefix("#/$defs/"))

    def validator_for(self, definition: str) -> Draft202012Validator:
        """Валидатор определения из $defs (например restUnitsStateResponse). Создаётся один раз."""
        if definition not in self._by_definition:
            schema = {"$ref": f"{self._root['$id']}#/$defs/{definition}"}
            validator = Draft202012Validator(schema, registry=self._registry, format_checker=FormatChecker())
            self._by_definition[definition] = validator
        return self._by_definition[definition]

    def validator_for_routing_key(self, routing_key: str) -> Draft202012Validator | None:
        """Валидатор, который соответствует routing key (x-routing-keys), или None для неизвестного ключа."""
        return self._by_routing_key.get(routing_key)
