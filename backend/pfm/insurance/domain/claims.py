"""Claim rules: derived status and remaining cover (research R8, R9)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.insurance.domain.types import RuleError

CLAIM_EVENTS = ("filed", "queried", "approved", "settled", "rejected", "closed")


@dataclass(frozen=True)
class ClaimEventFact:
    kind: str
    occurred_on: dt.date
    amount: Decimal | None = None


@dataclass(frozen=True)
class ClaimFact:
    claim_id: str
    kind: str  # cashless | reimbursement
    event_date: dt.date
    claimed_amount: Decimal
    insurer_paid_amount: Decimal | None
    events: tuple[ClaimEventFact, ...]


def status(events: list[ClaimEventFact] | tuple[ClaimEventFact, ...]) -> str:
    return events[-1].kind if events else "filed"


def check_event(
    kind: str,
    claimed: Decimal,
    amount: Decimal | None,
    reason: str | None,
    has_entry: bool,
    claim_kind: str,
) -> None:
    if kind not in CLAIM_EVENTS:
        raise RuleError("Choose a claim step from the list.")
    if kind == "settled":
        if amount is None:
            raise RuleError("Enter the amount the insurer settled.")
        if claim_kind == "reimbursement" and not has_entry:
            raise RuleError(
                "Match the bank credit that the insurer paid before you mark this settled."
            )
        if amount > claimed and not (reason or "").strip():
            raise RuleError("The settled amount is above the claim. Say why.")


def deduction(claimed: Decimal, settled: Decimal) -> Decimal:
    return max(claimed - settled, Decimal(0))


def counted_amount(claim: ClaimFact) -> Decimal:
    """What a claim uses of the cover: cashless uses the insurer's amount; a reimbursement uses
    its settled amount, or its approved amount while still pending. Rejected claims use nothing."""
    st = status(claim.events)
    if st == "rejected" or any(e.kind == "rejected" for e in claim.events):
        return Decimal(0)
    if claim.kind == "cashless":
        return claim.insurer_paid_amount if claim.insurer_paid_amount is not None else Decimal(0)
    settled = [e for e in claim.events if e.kind == "settled" and e.amount is not None]
    if settled:
        return settled[-1].amount or Decimal(0)
    approved = [e for e in claim.events if e.kind == "approved" and e.amount is not None]
    return approved[-1].amount or Decimal(0) if approved else Decimal(0)


def remaining_cover(
    sum_insured: Decimal | None, bonus: Decimal | None, claims: list[ClaimFact]
) -> Decimal | None:
    """Sum insured plus bonus, less what the term's claims used, never below zero."""
    if sum_insured is None:
        return None
    total = sum_insured + (bonus or Decimal(0))
    used = sum((counted_amount(c) for c in claims), Decimal(0))
    return max(total - used, Decimal(0))
