"""The synthetic F13 household and what it should give (tests/fixtures/anonymised/f13)."""

from __future__ import annotations

import json
import pathlib
from typing import Any

from pfm.optimizer.domain.model import InputSnapshot, restore

DIR = pathlib.Path(__file__).resolve().parents[2] / "fixtures/anonymised/f13"


def household() -> InputSnapshot:
    snapshot: InputSnapshot = restore(
        InputSnapshot, json.loads((DIR / "household.json").read_text("utf-8"))
    )
    return snapshot


def expected() -> dict[str, Any]:
    out: dict[str, Any] = json.loads((DIR / "expected.json").read_text("utf-8"))
    return out
