"""Slab tax, rebate (with marginal relief), surcharge and cess from a regime's rules."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from pfm.tax.domain.rules.model import RegimeRules, Slab
from pfm.tax.domain.types import ZERO


def round_to(value: Decimal, to: Decimal | None) -> Decimal:
    """Round half up to a multiple of `to`, only where the rule set names a rounding step."""
    if not to:
        return value
    return (value / to).quantize(Decimal(1), rounding=ROUND_HALF_UP) * to


def band_for(rules: RegimeRules, age: int | None) -> str:
    senior = rules.senior_age
    if age is not None and senior is not None and age >= senior and "senior" in rules.slabs:
        return "senior"
    return "default"


def slab_tax(income: Decimal, slabs: tuple[Slab, ...]) -> Decimal:
    tax = ZERO
    lower = ZERO
    for slab in slabs:
        if income <= lower:
            break
        upper = income if slab.upto is None else min(income, slab.upto)
        tax += (upper - lower) * slab.rate
        if slab.upto is None:
            break
        lower = slab.upto
    return tax


def rebate(income: Decimal, tax: Decimal, rules: RegimeRules) -> Decimal:
    """Rebate up to the rule's maximum at or below the threshold; marginal relief just above it."""
    rb = rules.rebate
    if income <= rb.threshold:
        return min(tax, rb.max)
    if rb.marginal_relief:
        excess = income - rb.threshold
        if tax > excess:
            return tax - excess
    return ZERO


def surcharge(income: Decimal, tax: Decimal, rules: RegimeRules) -> Decimal:
    rate = ZERO
    for above, band_rate in rules.surcharge:
        if income > above:
            rate = band_rate
    return tax * rate


def cess(tax_and_surcharge: Decimal, rules: RegimeRules) -> Decimal:
    return tax_and_surcharge * rules.cess_rate
