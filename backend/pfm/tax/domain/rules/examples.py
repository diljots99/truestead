"""Worked-example runner: the approval check. An example is a small profile and the tax the
author expects under each regime. Passing shows the rule set is internally consistent with those
examples; it is not proof of legal correctness (the review screen says so)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.tax.domain import engine
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    DeductionItem,
    Facts,
    IncomeItem,
    SalaryItem,
)

PASSING_NOTE = (
    "Passing the worked examples shows the rules agree with those examples. "
    "It does not prove the rules match the law."
)


@dataclass(frozen=True)
class Difference:
    field: str
    expected: str
    actual: str


@dataclass(frozen=True)
class ExampleResult:
    name: str
    passed: bool
    differences: tuple[Difference, ...] = field(default_factory=tuple)


def facts_of(profile: dict[str, Any], financial_year: int) -> Facts:
    salary = Decimal(profile.get("salary", "0"))
    interest = Decimal(profile.get("interest", "0"))
    return Facts(
        financial_year,
        profile.get("age"),
        salary=(SalaryItem("Example", salary),) if salary else (),
        income=(IncomeItem("Example interest", "interest", interest),) if interest else (),
        deductions=tuple(
            DeductionItem(f"Example {kind}", kind, Decimal(amount))
            for kind, amount in profile.get("deductions", {}).items()
        ),
    )


def run(rules: RuleSet) -> list[ExampleResult]:
    results: list[ExampleResult] = []
    for example in rules.raw.get("worked_examples", []):
        diffs: list[Difference] = []
        try:
            facts = facts_of(example["profile"], rules.financial_year)
            for regime, expected in example["expected"].items():
                got = engine.compute(facts, rules, regime)
                for key, want in expected.items():
                    actual = getattr(got, key)
                    if actual != Decimal(want):
                        diffs.append(Difference(f"{regime}.{key}", want, f"{actual}"))
        except (KeyError, InvalidOperation, AttributeError, TypeError) as exc:
            diffs.append(
                Difference("example", "a readable example", f"{type(exc).__name__}: {exc}")
            )
        results.append(ExampleResult(example.get("name", "unnamed"), not diffs, tuple(diffs)))
    return results
