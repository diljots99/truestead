"""FR-021: goals reads other modules through application layers only and never writes the ledger."""

from __future__ import annotations

import ast
from pathlib import Path

GOALS = Path(__file__).resolve().parents[3] / "pfm" / "goals"
ALLOWED_INFRA_OTHER = {"pfm.common", "pfm.identity", "pfm.audit", "pfm.tenancy"}


def modules() -> list[tuple[Path, ast.Module]]:
    return [
        (p, ast.parse(p.read_text(encoding="utf-8")))
        for p in GOALS.rglob("*.py")
        if "migrations" not in p.parts
    ]


def imported(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
        elif isinstance(node, ast.Import):
            names.extend(a.name for a in node.names)
    return names


def test_no_other_modules_models_or_ledger_writes() -> None:
    offenders = []
    for path, tree in modules():
        for name in imported(tree):
            if not name.startswith("pfm.") or name.startswith("pfm.goals"):
                continue
            if name.endswith(".models") or ".infrastructure" in name:
                offenders.append((path.name, name))
            ledger_write = name.startswith("pfm.ledger") and name != "pfm.ledger.application.events"
            if ledger_write and path.parts[-2] != "adapters":
                offenders.append((path.name, name))
    assert offenders == []


def test_domain_is_pure_and_application_has_no_web_or_task_framework() -> None:
    for path, tree in modules():
        layer = path.relative_to(GOALS).parts[0]
        banned = {
            "domain": ("django", "rest_framework", "celery"),
            "application": ("rest_framework", "celery"),
        }.get(layer)
        if banned is None:
            continue
        for name in imported(tree):
            assert not name.startswith(banned), (path.name, name)
