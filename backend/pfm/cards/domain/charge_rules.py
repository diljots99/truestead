"""Charge-type rules on a line's description (R8, OQ-8). Rules are data, never code."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CHARGE_TYPES = (
    "annual_joining_fee",
    "interest_revolving",
    "late_fee",
    "over_limit_fee",
    "emi_interest",
    "emi_processing_foreclosure_fee",
    "cash_advance_fee",
    "forex_markup",
    "fuel_surcharge",
    "fuel_surcharge_waiver",
    "other_fee",
    "tax_on_charge",
    "cashback",
    "reward_redemption",
)
BENEFIT_TYPES = ("cashback", "reward_redemption", "fuel_surcharge_waiver")
RULES_PATH = Path(__file__).resolve().parent.parent / "infrastructure" / "reference"


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: re.Pattern[str]
    charge_type: str
    confidence: str


@dataclass(frozen=True)
class Classification:
    charge_type: str
    rule_id: str
    confidence: str


def parse_rules(raw: list[dict[str, str]]) -> list[Rule]:
    rules = []
    for item in raw:
        if item["charge_type"] not in CHARGE_TYPES:
            raise ValueError(f"Unknown charge type {item['charge_type']!r} in rule {item['id']}")
        rules.append(
            Rule(
                item["id"],
                re.compile(item["pattern"], re.IGNORECASE),
                item["charge_type"],
                item["confidence"],
            )
        )
    return rules


@lru_cache(maxsize=1)
def default_rules() -> tuple[Rule, ...]:
    raw = json.loads((RULES_PATH / "charge_rules_v1.json").read_text(encoding="utf-8"))
    return tuple(parse_rules(raw["rules"]))


def classify(description: str, rules: tuple[Rule, ...] | None = None) -> Classification | None:
    """The first matching rule, or None (the line goes to the "needs a type" list)."""
    for rule in rules if rules is not None else default_rules():
        if rule.pattern.search(description):
            return Classification(rule.charge_type, rule.id, rule.confidence)
    return None


def is_benefit(charge_type: str) -> bool:
    return charge_type in BENEFIT_TYPES
