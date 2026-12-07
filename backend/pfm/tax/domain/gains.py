"""Capital gains: classify by the rule in force on the sale date, set off losses, carry forward."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.rules.model import GainRule, RuleSet
from pfm.tax.domain.types import ZERO, GainItem


@dataclass(frozen=True)
class GainResult:
    rule: GainRule
    net: Decimal  # after set-off, before the exemption
    taxable: Decimal  # after the exemption
    rate: Decimal | None


@dataclass(frozen=True)
class GainsOutcome:
    results: tuple[GainResult, ...]
    unclassified: tuple[str, ...]  # labels of gains no rule covers
    carry_forward: Decimal  # unabsorbed loss


def months_held(acquired: dt.date, sold: dt.date) -> int:
    months = (sold.year - acquired.year) * 12 + sold.month - acquired.month
    if sold.day < acquired.day:
        months -= 1
    return max(months, 0)


def classify(gain: GainItem, rules: RuleSet) -> GainRule | None:
    sold = dt.date.fromisoformat(gain.sold_on)
    held = months_held(dt.date.fromisoformat(gain.acquired_on), sold)
    for rule in rules.gains:
        if rule.asset_type != gain.asset_type:
            continue
        if sold < rule.effective_from or (rule.effective_to and sold > rule.effective_to):
            continue
        if held < rule.holding_months:
            continue
        if rule.max_holding_months is not None and held >= rule.max_holding_months:
            continue
        return rule
    return None


def compute(
    gains: tuple[GainItem, ...], rules: RuleSet, brought_forward: Decimal = ZERO
) -> GainsOutcome:
    buckets: dict[str, Decimal] = {}
    by_id: dict[str, GainRule] = {}
    unclassified: list[str] = []
    for g in gains:
        rule = classify(g, rules)
        if rule is None:
            unclassified.append(g.label)
            continue
        by_id[rule.id] = rule
        buckets[rule.id] = buckets.get(rule.id, ZERO) + (g.proceeds - g.cost)
    ordered = sorted(by_id.values(), key=lambda r: (r.setoff_order, r.id))
    # A loss in a bucket of order k offsets gains in buckets of order >= k.
    for loser in ordered:
        loss = -buckets[loser.id]
        if loss <= 0:
            continue
        for winner in ordered:
            if winner.setoff_order < loser.setoff_order or buckets[winner.id] <= 0:
                continue
            used = min(loss, buckets[winner.id])
            buckets[winner.id] -= used
            loss -= used
            if loss == 0:
                break
        buckets[loser.id] = -loss
    # Losses brought forward from earlier years offset any remaining gain.
    left = brought_forward
    for rule in ordered:
        if left <= 0:
            break
        if buckets[rule.id] > 0:
            used = min(left, buckets[rule.id])
            buckets[rule.id] -= used
            left -= used
    results = tuple(
        GainResult(r, buckets[r.id], max(ZERO, buckets[r.id] - r.exemption), r.rate)
        for r in ordered
    )
    carry = sum((-v for v in buckets.values() if v < 0), ZERO) + left
    return GainsOutcome(results, tuple(unclassified), carry)
