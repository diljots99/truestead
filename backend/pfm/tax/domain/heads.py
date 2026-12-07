"""Income heads: salary, house property, other sources and business (owner-entered)."""

from __future__ import annotations

from decimal import Decimal

from pfm.tax.domain import exemptions as ex
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    DERIVED,
    OWNER_ENTERED,
    ZERO,
    Facts,
    Head,
    IncomeItem,
    Line,
    PropertyItem,
    SalaryItem,
)


def salary_head(facts: Facts, rules: RuleSet, regime: str) -> tuple[Head, list[str]]:
    """Gross salary less allowed exemptions, then the standard deduction applied once (a job
    change does not double it). Company reimbursements never reach here (they are not income)."""
    lines: list[Line] = []
    items: tuple[SalaryItem, ...] = facts.salary
    for i, s in enumerate(items):
        lines.append(
            Line(
                f"salary.{i}",
                f"Salary from {s.employer}",
                "salary",
                s.gross,
                s.status,
                projected=s.projected,
                provisional=s.provisional,
                source_refs=s.source_refs,
            )
        )
    gross = sum((s.gross for s in items), ZERO)
    results, flags = ex.evaluate(
        rules, regime, tuple(s.exemptions for s in items), facts.exemption_inputs
    )
    allowed_total = ZERO
    for r in results:
        lines.append(
            Line(
                f"exemption.{r.id}",
                r.name,
                r.id,
                -r.amount,
                OWNER_ENTERED if r.id in facts.exemption_inputs else DERIVED,
                section_name=r.name,
                available=r.available,
            )
        )
        allowed_total += r.amount
    after = max(ZERO, gross - allowed_total)
    std = min(rules.regimes[regime].standard_deduction, after) if gross > 0 else ZERO
    if std > 0:
        lines.append(Line("salary.standard", "Standard deduction", "standard_deduction", -std))
    total = after - std
    return Head("salary", total, tuple(lines)), flags


def _property_income(p: PropertyItem, rules: RuleSet, regime: str) -> Decimal:
    if p.kind == "self_occupied":
        return -min(p.interest_paid, rules.hp_self_occupied_limit.get(regime, ZERO))
    annual = p.rent_received - p.municipal_tax
    std = annual * rules.hp_let_out_percent / Decimal(100) if annual > 0 else ZERO
    return annual - std - p.interest_paid


def house_property_head(facts: Facts, rules: RuleSet, regime: str) -> tuple[Head, Decimal]:
    """Returns the head (loss limited to the rule set's set-off limit) and the loss carried
    forward because of that limit."""
    lines: list[Line] = []
    total = ZERO
    for i, p in enumerate(facts.properties):
        amount = _property_income(p, rules, regime)
        total += amount
        lines.append(
            Line(
                f"house_property.{i}",
                p.label,
                "house_property",
                amount,
                p.status,
                source_refs=p.source_refs,
            )
        )
    carried = ZERO
    if total < 0:
        limit = rules.hp_loss_limit.get(regime, ZERO)
        if -total > limit:
            carried = -total - limit
            total = -limit
            lines.append(
                Line(
                    "house_property.limit",
                    "Loss above the set-off limit carried forward",
                    "house_property",
                    carried,
                )
            )
    return Head("house_property", total, tuple(lines)), carried


def _income_head(head: str, kinds: set[str], items: tuple[IncomeItem, ...]) -> Head:
    lines = tuple(
        Line(
            f"{head}.{i}",
            it.label,
            head,
            it.amount,
            it.status,
            projected=it.projected,
            source_refs=it.source_refs,
        )
        for i, it in enumerate(it for it in items if it.kind in kinds)
    )
    return Head(head, sum((ln.amount for ln in lines), ZERO), lines)


def other_sources_head(facts: Facts) -> Head:
    return _income_head("other_sources", {"interest", "dividend", "other"}, facts.income)


def business_head(facts: Facts) -> Head:
    return _income_head("business", {"business"}, facts.income)
