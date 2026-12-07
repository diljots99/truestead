from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pfm.tax.domain.rules import model

FIXTURE = (
    Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/f14/rule_set_synthetic.json"
)


def load_content() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text("utf-8"))  # type: ignore[no-any-return]


@pytest.fixture
def content() -> dict[str, Any]:
    return copy.deepcopy(load_content())


@pytest.fixture
def rules(content: dict[str, Any]) -> model.RuleSet:
    return model.parse(content)


def D(x: str | int) -> Decimal:
    return Decimal(str(x))
