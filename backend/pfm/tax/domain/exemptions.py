"""Exemptions from a Form 16 figure or an owner-entered figure. Formula-driven exemptions (for
example HRA) are not computed in v1: they are flagged for the chartered accountant (OQ-4)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import ZERO


@dataclass(frozen=True)
class ExemptionResult:
    id: str
    name: str
    amount: Decimal  # the allowed amount (positive)
    claimed: Decimal
    available: bool


def evaluate(
    rules: RuleSet,
    regime: str,
    per_employer: tuple[Mapping[str, Decimal], ...],
    owner_inputs: Mapping[str, Decimal],
) -> tuple[list[ExemptionResult], list[str]]:
    results: list[ExemptionResult] = []
    flags: list[str] = []
    for rule in rules.exemptions.values():
        claimed = sum((m.get(rule.id, ZERO) for m in per_employer), ZERO) + owner_inputs.get(
            rule.id, ZERO
        )
        if claimed <= 0:
            continue
        if rule.input == "formula":
            flags.append(
                f"{rule.name}: calculated from a formula the planner does not apply; "
                "flagged for your chartered accountant."
            )
            continue
        available = regime in rule.regimes
        allowed = ZERO
        if available:
            allowed = claimed if rule.max is None else min(claimed, rule.max)
        results.append(ExemptionResult(rule.id, rule.name, allowed, claimed, available))
    return results, flags
