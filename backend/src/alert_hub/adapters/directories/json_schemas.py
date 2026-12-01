"""JSON Schema справочников из contracts/directories.schema.json (FR-11; AGENTS 4, п. 22).

Схема читается один раз при старте API. Пропущенные необязательные поля дополняются значениями default
из схемы: так в БД не попадает NULL там, где у столбца есть значение по умолчанию.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from alert_hub.application.ports.directories import DirectoryItem, InvalidDirectoryError
from alert_hub.domain.directories.names import DirectoryName

SCHEMA_FILE = "directories.schema.json"
MAX_PROBLEMS = 20
"""Сколько проблем вернуть в ответе: администратору хватит первых, чтобы понять, что не так."""


class JsonSchemaDirectories:
    """Реализация DirectorySchemas."""

    def __init__(self, contracts_dir: Path) -> None:
        root: dict[str, Any] = json.loads((contracts_dir / SCHEMA_FILE).read_text(encoding="utf-8"))
        registry: Registry[Any] = Registry().with_resource(root["$id"], Resource.from_contents(root))
        self._validators: dict[DirectoryName, Draft202012Validator] = {}
        self._defaults: dict[DirectoryName, dict[str, Any]] = {}
        for name in DirectoryName:
            definition = root["$defs"][name.value]
            schema = {"$ref": f"{root['$id']}#/$defs/{name.value}"}
            self._validators[name] = Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
            self._defaults[name] = _defaults(definition)

    def normalize(self, name: DirectoryName, items: Sequence[DirectoryItem]) -> list[dict[str, Any]]:
        """Записи с подставленными default. Ошибки схемы — InvalidDirectoryError с путём до поля."""
        validator = self._validators[name]
        problems = [
            f"Запись {index}{_path(error.absolute_path)}: {error.message}"
            for index, item in enumerate(items)
            for error in validator.iter_errors(item)
        ]
        if problems:
            raise InvalidDirectoryError("Справочник не прошёл проверку JSON Schema", problems[:MAX_PROBLEMS])
        return [{**self._defaults[name], **item} for item in items]


def _defaults(definition: Mapping[str, Any]) -> dict[str, Any]:
    properties: Mapping[str, Any] = definition.get("properties", {})
    return {field: spec["default"] for field, spec in properties.items() if "default" in spec}


def _path(path: Sequence[Any]) -> str:
    return "".join(f".{part}" if isinstance(part, str) else f"[{part}]" for part in path)
