"""Проверка сообщений по схемам из contracts/ — тем же, по которым их принимает Alert Hub."""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"


def problems(schema_file: str, document: Any) -> list[str]:
    """Пустой список — документ подходит под схему."""
    schema = json.loads((CONTRACTS / schema_file).read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    return [error.message for error in validator.iter_errors(document)]
