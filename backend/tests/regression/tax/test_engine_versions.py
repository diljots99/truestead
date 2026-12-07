"""Each engine version keeps its published results: a new engine version must be added next to the
old one, never replace it, so saved estimates stay reproducible."""

from __future__ import annotations

from tests.support.tax import synthetic

from pfm.tax.domain.rules import examples, model
from pfm.tax.domain.types import ENGINE_VERSION


def test_engine_1_reproduces_every_worked_example_of_the_synthetic_rule_set() -> None:
    assert ENGINE_VERSION == "tax-engine-1"
    results = examples.run(model.parse(synthetic()))
    assert results and all(r.passed for r in results)
