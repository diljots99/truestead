"""Clubbing flag detector: flags only; income is never moved between people (FR-004)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class GiftOrJointFact:
    label: str
    kind: str  # "gift_to_spouse" | "gift_to_minor" | "minor_income"
    amount: Decimal


MESSAGES = {
    "gift_to_spouse": "Income from money gifted to a spouse may be added to the giver's income.",
    "gift_to_minor": "Income from money gifted to a minor child may be added to a parent's income.",
    "minor_income": "A minor child's income may be added to a parent's income.",
}


def flags(facts: tuple[GiftOrJointFact, ...]) -> list[str]:
    return [
        f"{f.label}: {MESSAGES[f.kind]} Not moved by this planner."
        for f in facts
        if f.kind in MESSAGES
    ]
