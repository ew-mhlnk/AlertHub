"""Проверка лимитов читаемости из AGENTS 7.1: файл не длиннее 250 строк, функция не длиннее 30 строк.

Строки функции считаются от def до последней строки тела, без docstring. Запуск: python scripts/check_code_size.py
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKED_DIRS = ("backend/src", "backend/alembic", "mocks", "tests", "tms_bridge/src", "tms_bridge/tests")
MAX_FILE_LINES = 250
MAX_FUNCTION_LINES = 30


def _docstring_lines(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    first = function.body[0]
    is_docstring = isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
    if not is_docstring or not isinstance(first.value.value, str):
        return 0
    return (first.end_lineno or first.lineno) - first.lineno + 1


def _problems_in(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    relative = path.relative_to(ROOT)
    problems = []
    line_count = len(source.splitlines())
    if line_count > MAX_FILE_LINES:
        problems.append(f"{relative}: {line_count} строк (максимум {MAX_FILE_LINES})")
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        length = (node.end_lineno or node.lineno) - node.lineno + 1 - _docstring_lines(node)
        if length > MAX_FUNCTION_LINES:
            problems.append(f"{relative}:{node.lineno} {node.name}: {length} строк (максимум {MAX_FUNCTION_LINES})")
    return problems


def main() -> int:
    """Печатает нарушения и возвращает 1, если они есть."""
    problems = []
    for directory in CHECKED_DIRS:
        for path in sorted((ROOT / directory).rglob("*.py")):
            if ".venv" not in path.parts:
                problems.extend(_problems_in(path))
    for problem in problems:
        print(problem)  # noqa: T201 — это консольная утилита
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
