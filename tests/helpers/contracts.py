"""Загрузка схем из contracts/ и валидаторы по routing key или по имени определения."""

import json
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

CONTRACTS_DIR = Path(__file__).resolve().parents[2] / "contracts"


@cache
def load_schema(file_name: str) -> dict[str, Any]:
    """JSON Schema из contracts/ (результат кэшируется, не изменяйте его)."""
    loaded: dict[str, Any] = json.loads((CONTRACTS_DIR / file_name).read_text(encoding="utf-8"))
    return loaded


@cache
def load_openapi() -> dict[str, Any]:
    """contracts/openapi.yaml как словарь."""
    loaded: dict[str, Any] = yaml.safe_load((CONTRACTS_DIR / "openapi.yaml").read_text(encoding="utf-8"))
    return loaded


def validator_for(file_name: str, definition: str | None = None) -> Draft202012Validator:
    """Валидатор всей схемы или её определения из $defs, с проверкой форматов (uuid, date-time)."""
    root = load_schema(file_name)
    registry: Registry[Any] = Registry().with_resource(root["$id"], Resource.from_contents(root))
    schema: dict[str, Any] = root if definition is None else {"$ref": f"{root['$id']}#/$defs/{definition}"}
    return Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())


def validator_for_routing_key(file_name: str, routing_key: str) -> Draft202012Validator:
    """Валидатор, который консьюмер выберет по routing key (x-routing-keys)."""
    pointer: str = load_schema(file_name)["x-routing-keys"][routing_key]
    return validator_for(file_name, pointer.removeprefix("#/$defs/"))


def errors(validator: Draft202012Validator, instance: object) -> list[str]:
    """Тексты ошибок валидации (пустой список — сообщение корректно)."""
    return [error.message for error in validator.iter_errors(instance)]
