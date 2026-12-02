from __future__ import annotations

import time

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.ingestion.domain import engine, reader_schema
from pfm.ingestion.domain.layout import Layout, Line
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.property


@settings(max_examples=40, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(st.text(alphabet="0123456789/ .,-ABCDabcd", max_size=60), max_size=40))
def test_same_layout_always_gives_the_same_extraction(texts: list[str]) -> None:
    layout = Layout("pdf", tuple(Line(t, page=1) for t in texts))
    definition = gen.definition("slice.credit_card.pdf")
    first = engine.run(definition, layout)
    assert first == engine.run(definition, layout)
    for row in first.lines:  # amounts are exact decimals, never floats
        assert row.amount is None or not isinstance(row.amount, float)


def test_adversarial_patterns_stay_linear() -> None:
    """A catastrophic pattern for a backtracking engine finishes at once on RE2 (FR-009a)."""
    definition = gen.definition("slice.credit_card.pdf")
    definition["table"]["line_regex"] = r"^(?P<date>(a+)+)$"
    reader_schema.validate(definition)
    layout = Layout("pdf", (Line("Transaction details", page=1), Line("a" * 5000 + "!", page=1)))
    started = time.perf_counter()
    engine.run(definition, layout)
    assert time.perf_counter() - started < 1.0
