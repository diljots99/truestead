"""SC-001: the engine equals an independent naive calculator, to the rupee."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.tax.domain import engine
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import DeductionItem, Facts, IncomeItem, SalaryItem
from tests.oracle.tax import oracle

from .conftest import D

PROFILES = [
    (500000, 0, 0, 0, False),
    (1200000, 20000, 150000, 25000, False),
    (3000000, 100000, 300000, 70000, True),
    (150000, 0, 0, 0, True),
    (9000000, 500000, 0, 0, False),
    (510000, 0, 0, 0, False),
    (0, 50000, 0, 0, False),
]


def facts_for(salary: int, interest: int, invest: int, health: int, senior: bool) -> Facts:
    return Facts(
        2090,
        65 if senior else 40,
        salary=(SalaryItem("Acme", D(salary)),) if salary else (),
        income=(IncomeItem("Bank", "interest", D(interest)),) if interest else (),
        deductions=tuple(
            d
            for d in (
                DeductionItem("PPF", "ppf", D(invest)) if invest else None,
                DeductionItem("Mediclaim", "health_premium", D(health)) if health else None,
            )
            if d
        ),
    )


@pytest.mark.parametrize("profile", PROFILES)
def test_engine_equals_oracle(rules: RuleSet, profile: tuple[int, int, int, int, bool]) -> None:
    salary, interest, invest, health, senior = profile
    f = facts_for(*profile)
    for regime in ("old", "new"):
        want = oracle.tax(regime, D(salary), D(interest), D(invest), D(health), senior)
        assert engine.compute(f, rules, regime).total_tax == want, (regime, profile)


@given(
    st.integers(0, 20_000_000),
    st.integers(0, 2_000_000),
    st.integers(0, 400_000),
    st.integers(0, 100_000),
    st.booleans(),
)
def test_engine_equals_oracle_everywhere(
    salary: int, interest: int, invest: int, health: int, senior: bool
) -> None:
    from tests.unit.tax.conftest import load_content
    from pfm.tax.domain.rules import model

    rules = model.parse(load_content())
    f = facts_for(salary, interest, invest, health, senior)
    for regime in ("old", "new"):
        want = oracle.tax(regime, D(salary), D(interest), D(invest), D(health), senior)
        assert engine.compute(f, rules, regime).total_tax == want
