"""compute(facts, rules, regime): deterministic, no I/O (research R1, R8).

Order: heads -> set-off of losses brought forward -> deductions -> slab tax on normal income,
rate-based tax on special-rate gains -> rebate -> surcharge -> cess."""

from __future__ import annotations

from decimal import Decimal

from pfm.tax.domain import deductions as ded
from pfm.tax.domain import gains as cg
from pfm.tax.domain import heads, slabs
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    DERIVED,
    ZERO,
    Computation,
    Facts,
    Head,
    Line,
    SourceRef,
)


def _brought_forward(facts: Facts, head: str) -> Decimal:
    return sum((x.amount for x in facts.losses if x.head == head), ZERO)


def _apply_loss(head: Head, loss: Decimal, label: str) -> tuple[Head, Decimal]:
    """Set a brought-forward loss off against a positive head; returns the head and what is left."""
    if loss <= 0 or head.total <= 0:
        return head, loss
    used = min(loss, head.total)
    line = Line(f"{head.head}.loss_bf", label, head.head, -used)
    return Head(head.head, head.total - used, (*head.lines, line)), loss - used


def deduction_results(facts: Facts, rules: RuleSet, regime: str) -> list[ded.SectionResult]:
    age_band = slabs.band_for(rules.regimes[regime], facts.age)
    return ded.compute(facts.deductions, rules, regime, age_band)


def compute(facts: Facts, rules: RuleSet, regime: str) -> Computation:
    rr = rules.regimes[regime]
    flags: list[str] = []
    carry: dict[str, Decimal] = {}

    salary, exemption_flags = heads.salary_head(facts, rules, regime)
    flags += exemption_flags
    prop, hp_carry = heads.house_property_head(facts, rules, regime)
    other = heads.other_sources_head(facts)
    business = heads.business_head(facts)

    prop, hp_left = _apply_loss(prop, _brought_forward(facts, "house_property"), "House property loss brought forward")
    business, biz_left = _apply_loss(business, _brought_forward(facts, "business"), "Business loss brought forward")
    carry_hp = hp_carry + hp_left
    if carry_hp:
        carry["house_property"] = carry_hp
    if biz_left:
        carry["business"] = biz_left

    outcome = cg.compute(facts.gains, rules, _brought_forward(facts, "capital_gains"))
    flags += [f"No capital-gains rule covers {label}; excluded." for label in outcome.unclassified]
    if outcome.carry_forward:
        carry["capital_gains"] = outcome.carry_forward
    gain_lines = tuple(
        Line(f"capital_gains.{r.rule.id}", f"Gains ({r.rule.id})", r.rule.id, r.taxable, DERIVED)
        for r in outcome.results
        if r.taxable
    )
    normal_gains = sum((r.taxable for r in outcome.results if r.rate is None), ZERO)
    special_gains = sum((r.taxable for r in outcome.results if r.rate is not None), ZERO)
    gains_head = Head("capital_gains", normal_gains + special_gains, gain_lines)

    heads_all = (salary, prop, gains_head, other, business)
    normal_income = salary.total + prop.total + normal_gains + other.total + business.total
    gross_total = normal_income + special_gains

    results = deduction_results(facts, rules, regime)
    ded_lines: list[Line] = [
        Line(
            f"deduction.{r.section}",
            r.name,
            r.section,
            r.allowed,
            DERIVED,
            section_name=r.name,
            available=r.available,
            source_refs=tuple(
                ref for it, _ in r.items for ref in it.source_refs
            ),
        )
        for r in results
        if r.claimed or r.available
    ]
    allowed_total = sum((r.allowed for r in results), ZERO)
    applied = min(allowed_total, max(ZERO, normal_income))
    if applied < allowed_total:
        ded_lines.append(
            Line("deduction.cap", "Limited to income", "cap", applied - allowed_total)
        )
    sections_applied = tuple(r.section for r in results if r.allowed > 0)

    taxable_normal = slabs.round_to(max(ZERO, normal_income - applied), rules.rounding.get("taxable_income"))
    taxable_total = taxable_normal + special_gains
    slab_tax = slabs.slab_tax(taxable_normal, rr.slabs[slabs.band_for(rr, facts.age)])
    special_tax = sum((r.taxable * r.rate for r in outcome.results if r.rate is not None), ZERO)
    before = slab_tax + special_tax
    rebate = slabs.rebate(taxable_total, slab_tax, rr)
    net = before - rebate
    sur = slabs.surcharge(taxable_total, net, rr)
    cess = slabs.cess(net + sur, rr)
    total = slabs.round_to(net + sur + cess, rules.rounding.get("total_tax"))
    return Computation(
        regime=regime,
        heads=heads_all,
        gross_total_income=gross_total,
        deductions=tuple(ded_lines),
        taxable_income=taxable_total,
        special_rate_income=special_gains,
        tax_before_rebate=before,
        rebate=rebate,
        surcharge=sur,
        cess=cess,
        total_tax=total,
        sections_applied=sections_applied,
        carry_forward=carry,
        flags=tuple(flags),
    )


def marginal_rate(facts: Facts, rules: RuleSet, regime: str, step: Decimal = Decimal(10000)) -> Decimal:
    """Extra tax (with surcharge and cess) on the next `step` of other income, as a fraction."""
    from dataclasses import replace

    from pfm.tax.domain.types import IncomeItem

    bumped = replace(
        facts, income=(*facts.income, IncomeItem("marginal", "other", step, DERIVED))
    )
    base = compute(facts, rules, regime).total_tax
    return (compute(bumped, rules, regime).total_tax - base) / step


def refs_of(computation: Computation) -> dict[str, tuple[SourceRef, ...]]:
    out: dict[str, tuple[SourceRef, ...]] = {}
    for head in computation.heads:
        for line in head.lines:
            out[line.id] = line.source_refs
    for line in computation.deductions:
        out[line.id] = line.source_refs
    return out
