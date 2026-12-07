"""Invariants of the engine (Hypothesis): monotonic tax, determinism, regime isolation."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.tax.domain import engine, whatif
from pfm.tax.domain.rules import model
from pfm.tax.domain.types import DeductionItem, Facts, SalaryItem
from tests.unit.tax.conftest import load_content

RULES = model.parse(load_content())


def salary(x: int, age: int = 40, ded: tuple[DeductionItem, ...] = ()) -> Facts:
    return Facts(2090, age, salary=(SalaryItem("A", Decimal(x)),), deductions=ded)


@given(st.integers(0, 10_000_000), st.integers(0, 1_000_000))
def test_tax_never_falls_when_income_rises(base: int, extra: int) -> None:
    for regime in ("old", "new"):
        low = engine.compute(salary(base), RULES, regime).total_tax
        high = engine.compute(salary(base + extra), RULES, regime).total_tax
        assert high >= low


@given(st.integers(0, 10_000_000), st.integers(0, 500_000))
def test_old_only_deductions_never_touch_the_new_regime(income: int, amount: int) -> None:
    plain = engine.compute(salary(income), RULES, "new")
    with_ded = engine.compute(
        salary(income, ded=(DeductionItem("PPF", "ppf", Decimal(amount)),)), RULES, "new"
    )
    assert plain.total_tax == with_ded.total_tax


@given(st.integers(0, 10_000_000), st.integers(0, 500_000))
def test_whatif_deduction_never_raises_old_regime_tax(income: int, amount: int) -> None:
    out = whatif.run(
        salary(income), RULES, (whatif.HypotheticalItem("deduction", Decimal(amount), "s_invest"),)
    )
    old = next(r for r in out.regimes if r.regime == "old")
    assert old.change <= 0


@given(st.integers(0, 10_000_000), st.integers(18, 90))
def test_engine_is_deterministic(income: int, age: int) -> None:
    f = salary(income, age)
    assert engine.compute(f, RULES, "old") == engine.compute(f, RULES, "old")
