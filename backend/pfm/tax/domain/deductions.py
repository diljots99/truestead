"""Deduction sections: limits, group limits, regime availability, age variants and room."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from pfm.tax.domain.rules.model import RuleSet, SectionRule
from pfm.tax.domain.types import ZERO, DeductionItem

POSSIBLY_ELIGIBLE = "possibly_eligible"
COUNTED = "counted"


@dataclass(frozen=True)
class SectionResult:
    section: str
    name: str
    regimes: tuple[str, ...]
    limit: Decimal | None
    claimed: Decimal
    allowed: Decimal
    excess: Decimal
    room: Decimal | None
    available: bool
    items: tuple[tuple[DeductionItem, str], ...] = field(default_factory=tuple)  # (item, state)


def section_limit(sec: SectionRule, age_band: str) -> Decimal | None:
    return sec.age_variants.get(age_band, sec.limit)


def _section_of(item: DeductionItem, rules: RuleSet) -> str | None:
    if item.section:
        return item.section if item.section in rules.sections else None
    for sec in rules.sections.values():
        if item.kind in sec.qualifying_kinds:
            return sec.id
    return None


def possibly_eligible(items: tuple[DeductionItem, ...], rules: RuleSet) -> list[DeductionItem]:
    """Payments no section claims yet: listed for the owner to confirm, never hidden (Principle IV)."""
    return [i for i in items if _section_of(i, rules) is None]


def compute(
    items: tuple[DeductionItem, ...], rules: RuleSet, regime: str, age_band: str
) -> list[SectionResult]:
    grouped: dict[str, list[DeductionItem]] = {s: [] for s in rules.sections}
    for item in items:
        sec = _section_of(item, rules)
        if sec is not None:
            grouped[sec].append(item)
    group_used: dict[str, Decimal] = {}
    results: list[SectionResult] = []
    for sid in sorted(rules.sections):
        sec = rules.sections[sid]
        claimed = sum((i.amount for i in grouped[sid]), ZERO)
        limit = section_limit(sec, age_band)
        available = regime in sec.regimes
        allowed = ZERO
        room: Decimal | None = None
        if available:
            allowed = claimed if limit is None else min(claimed, limit)
            room = None if limit is None else limit - allowed
            if sec.group:
                _, glimit = rules.groups[sec.group]
                remaining = glimit - group_used.get(sec.group, ZERO)
                allowed = min(allowed, max(ZERO, remaining))
                group_used[sec.group] = group_used.get(sec.group, ZERO) + allowed
                group_room = glimit - group_used[sec.group]
                room = group_room if room is None else min(room, group_room)
        results.append(
            SectionResult(
                sid,
                sec.name,
                sec.regimes,
                limit,
                claimed,
                allowed,
                claimed - allowed,
                room,
                available,
                tuple((i, COUNTED) for i in grouped[sid]),
            )
        )
    return results
