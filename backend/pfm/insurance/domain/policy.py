"""Policy rules: type and treatment, nominee shares, conditions and totals by type."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from pfm.insurance.domain.types import (
    FREQUENCIES,
    POLICY_TYPES,
    PROVIDER_KINDS,
    SAVINGS_TYPES,
    RuleError,
    treatment_for,
)

HUNDRED = Decimal(100)


def validate_policy(
    *,
    policy_type: str,
    provider_kind: str,
    condition_text: str | None,
    term_start: dt.date | None,
    term_end: dt.date | None,
    sum_assured: Decimal | None,
    currency: str = "INR",
) -> str:
    """Check a policy's own fields and return its treatment (protection or savings)."""
    if policy_type not in POLICY_TYPES:
        raise RuleError("Choose one of the listed policy types.")
    if provider_kind not in PROVIDER_KINDS:
        raise RuleError("Say whether the policy is self-paid, from an employer or complimentary.")
    if provider_kind != "self_paid" and not (condition_text or "").strip():
        raise RuleError(
            "Say when this cover stops, for example 'valid while employed' or 'valid while the "
            "card is active'."
        )
    if term_start and term_end and term_end < term_start:
        raise RuleError("The term cannot end before it starts.")
    if sum_assured is not None and sum_assured < 0:
        raise RuleError("The sum insured cannot be negative.")
    if currency != "INR":
        raise RuleError("Premiums are recorded in rupees only for now.")
    return treatment_for(policy_type)


def validate_nominee_shares(shares: list[Decimal]) -> None:
    """No nominees is allowed; any nominees must share exactly 100%."""
    if shares and sum(shares, Decimal(0)) != HUNDRED:
        raise RuleError("Nominee shares must add up to exactly 100%.")
    if any(s <= 0 for s in shares):
        raise RuleError("Each nominee needs a share above zero.")


def validate_frequency(frequency: str) -> None:
    if frequency not in FREQUENCIES:
        raise RuleError("Choose single, monthly, quarterly, half-yearly or yearly.")


def requires_asset_account(policy_type: str) -> bool:
    return policy_type in SAVINGS_TYPES


@dataclass(frozen=True)
class CoverItem:
    policy_id: object
    policy_type: str
    sum_assured: Decimal | None


@dataclass(frozen=True)
class CoverTotals:
    by_type: dict[str, Decimal]
    unknown: tuple[object, ...]  # policies left out of the totals because the sum is Unknown


def totals_by_type(items: list[CoverItem]) -> CoverTotals:
    """Cover per type; a policy with an unknown sum insured is listed, never counted as zero."""
    totals: dict[str, Decimal] = defaultdict(Decimal)
    unknown: list[object] = []
    for item in items:
        if item.sum_assured is None:
            unknown.append(item.policy_id)
        else:
            totals[item.policy_type] += item.sum_assured
    return CoverTotals(dict(totals), tuple(unknown))
