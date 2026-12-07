"""The shared reference datasets (versioned, read-only; data-model.md "Shared reference data")."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).parent / "reference"


@cache
def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return data


def lender_aliases() -> dict[str, str]:
    """Normalised bureau lender name to institution code."""
    raw = load("lender_aliases_v1")["aliases"]
    return {name: row["institution_code"] for name, row in raw.items()}


def type_map() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = load("credit_type_map_v1")["types"]
    return out


def status_map() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = load("adverse_status_map_v1")["statuses"]
    return out


def scale_for(bureau: str) -> tuple[int, int]:
    row = load("bureau_scales_v1")["scales"][bureau]
    return int(row["min"]), int(row["max"])


def templates() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = load("credit_suggestion_templates_v1")["rules"]
    return out


DATASET_VERSIONS = {
    "lender_aliases": "lender_aliases_v1",
    "credit_type_map": "credit_type_map_v1",
    "adverse_status_map": "adverse_status_map_v1",
    "templates": "credit_suggestion_templates_v1",
}
