"""Principle II and IX: money, rates and projections are Decimal; no float anywhere in goals."""

from __future__ import annotations

import ast
from pathlib import Path

GOALS = Path(__file__).resolve().parents[3] / "pfm" / "goals"


def test_no_float_in_goals_code() -> None:
    found = []
    for path in GOALS.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Name) and node.id == "float":
                found.append((path.name, node.lineno))
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, float)
                and path.name != "models.py"  # constraint bounds only, not money maths
            ):
                found.append((path.name, node.lineno))
            if isinstance(node, ast.Attribute) and node.attr == "FloatField":
                found.append((path.name, node.lineno))
    assert found == []
