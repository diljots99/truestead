"""Hypothetical items applied to facts; pure arithmetic, never a recommendation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from pfm.tax.domain import engine
from pfm.tax.domain.compare import compare
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    INFERRED,
    REGIMES,
    ZERO,
    Computation,
    DeductionItem,
    Facts,
    IncomeItem,
)

SCENARIO_LABEL = (
    "Scenario only: shows the arithmetic of the items you entered, not a recommendation."
)


@dataclass(frozen=True)
class HypotheticalItem:
    kind: str  # "deduction" | "income" | "exemption"
    amount: Decimal
    section: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class RegimeDelta:
    regime: str
    base_tax: Decimal
    scenario_tax: Decimal
    change: Decimal
    unavailable_items: tuple[str, ...]


@dataclass(frozen=True)
class NoBenefit:
    label: str
    amount: Decimal
    reason: str


@dataclass(frozen=True)
class WhatIfOutcome:
    regimes: tuple[RegimeDelta, ...]
    lower_base: str
    lower_scenario: str
    no_benefit: tuple[NoBenefit, ...]


def apply(facts: Facts, items: tuple[HypotheticalItem, ...]) -> Facts:
    deductions = list(facts.deductions)
    income = list(facts.income)
    exemptions = dict(facts.exemption_inputs)
    for n, it in enumerate(items):
        label = it.label or f"Scenario item {n + 1}"
        if it.kind == "deduction":
            deductions.append(DeductionItem(label, "scenario", it.amount, it.section, INFERRED))
        elif it.kind == "income":
            income.append(IncomeItem(label, "other", it.amount, INFERRED))
        else:
            key = it.section or ""
            exemptions[key] = exemptions.get(key, ZERO) + it.amount
    return replace(
        facts, deductions=tuple(deductions), income=tuple(income), exemption_inputs=exemptions
    )


def run(facts: Facts, rules: RuleSet, items: tuple[HypotheticalItem, ...]) -> WhatIfOutcome:
    scenario = apply(facts, items)
    deltas: list[RegimeDelta] = []
    base: dict[str, Computation] = {}
    after: dict[str, Computation] = {}
    for regime in REGIMES:
        base[regime] = engine.compute(facts, rules, regime)
        after[regime] = engine.compute(scenario, rules, regime)
        unavailable = tuple(
            it.label or it.section or it.kind
            for it in items
            if it.kind == "deduction"
            and it.section
            and (
                it.section not in rules.sections or regime not in rules.sections[it.section].regimes
            )
        )
        deltas.append(
            RegimeDelta(
                regime,
                base[regime].total_tax,
                after[regime].total_tax,
                after[regime].total_tax - base[regime].total_tax,
                unavailable,
            )
        )
    no_benefit = _no_benefit(facts, rules, items)
    return WhatIfOutcome(
        tuple(deltas),
        compare(base["old"], base["new"]).lower_regime,
        compare(after["old"], after["new"]).lower_regime,
        no_benefit,
    )


def _no_benefit(
    facts: Facts, rules: RuleSet, items: tuple[HypotheticalItem, ...]
) -> tuple[NoBenefit, ...]:
    """The part of a deduction that exceeds its section limit in every regime that has it."""
    out: list[NoBenefit] = []
    for regime in REGIMES:
        before = {r.section: r for r in engine.deduction_results(facts, rules, regime)}
        scenario = apply(facts, items)
        after = {r.section: r for r in engine.deduction_results(scenario, rules, regime)}
        for sid, row in after.items():
            if not row.available:
                continue
            extra = row.excess - before[sid].excess
            if extra > 0:
                out.append(NoBenefit(row.name, extra, "exceeds the section limit"))
    unique: dict[tuple[str, Decimal], NoBenefit] = {(n.label, n.amount): n for n in out}
    return tuple(unique.values())
