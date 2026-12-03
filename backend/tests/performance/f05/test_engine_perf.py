"""T146: rule evaluation stays fast: under 1 ms a line with 500 rules, 300 lines in under 5 s."""

from __future__ import annotations

import time
import uuid
from decimal import Decimal

import pytest

from pfm.categorisation.domain.matching import CompiledRule, Facts, resolve

pytestmark = pytest.mark.performance


def rules(n: int) -> list[CompiledRule]:
    return [
        CompiledRule(
            uuid.uuid4(),
            f"Rule {i}",
            [{"kind": "narration_contains", "value": f"MERCHANT{i} SHOP"}],
            uuid.uuid4(),
            1,
            10,
        )
        for i in range(n)
    ]


def line(i: int) -> Facts:
    return Facts(
        amount=Decimal("250.00"),
        direction="debit",
        account_id=uuid.uuid4(),
        narration=f"UPI/DR/{i}/MERCHANT{i % 600} SHOP/HDFC",
    )


def test_five_hundred_rules_over_three_hundred_lines() -> None:
    compiled = rules(500)
    facts = [line(i) for i in range(300)]
    started = time.perf_counter()
    for f in facts:
        resolve(compiled, f)
    elapsed = time.perf_counter() - started
    assert elapsed < 5.0, f"{elapsed:.2f}s"
    assert elapsed / len(facts) < 0.001, f"{elapsed / len(facts) * 1000:.2f} ms a line"
