"""Pairing the two sides of an own-account transfer (research R8). Pure: no database.

An *outflow* is money leaving one tracked account and an *inflow* is money reaching another. A
pair is proposed when the dates are within the household's window and the amounts agree, allowing
a small fee on the way. Only an unambiguous pair that also shares a payment reference is linked
without asking, so a wrong automatic link is never made (SC-002).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.money import Money

SAME_AMOUNT = "same_amount"
FEE_DIFFERENCE = "fee_difference"
DAYS_APART = "days_apart"
SAME_REFERENCE = "same_reference"
NARRATION_MATCH = "narration_match"
SOLE_CANDIDATE = "sole_candidate"
OWN_UPI_ID = "own_upi_id"


@dataclass(frozen=True)
class Candidate:
    """One side of a possible transfer, as the matcher sees it."""

    line_id: uuid.UUID
    entry_id: uuid.UUID
    account_id: uuid.UUID  # the financial account
    date: dt.date
    amount: Money
    references: frozenset[str] = frozenset()
    description: str = ""
    # lower-case words that identify this account in a narration: nickname, institution, last four
    names: frozenset[str] = frozenset()
    # own accounts whose UPI id this narration carries (spec 024, R10)
    upi_accounts: frozenset[uuid.UUID] = frozenset()


@dataclass(frozen=True)
class MatchSettings:
    window_days: int = 3
    fee_tolerance_amount: Decimal = Decimal("500")
    fee_tolerance_pct: Decimal = Decimal("1")


@dataclass(frozen=True)
class Reason:
    code: str
    value: str | None = None


@dataclass(frozen=True)
class Pairing:
    outflow: Candidate
    inflow: Candidate
    fee_difference: Money | None
    reasons: tuple[Reason, ...]

    @property
    def key(self) -> tuple[uuid.UUID, uuid.UUID]:
        return (self.outflow.line_id, self.inflow.line_id)

    @property
    def same_amount(self) -> bool:
        return self.fee_difference is None


@dataclass(frozen=True)
class Decision:
    pairing: Pairing
    auto_link: bool
    outflow_choices: int  # how many inflows this outflow could pair with
    inflow_choices: int


def fee_limit(amount: Money, settings: MatchSettings) -> Decimal:
    """The most that may go missing on the way: the lower of the fixed and percentage limits."""
    return min(settings.fee_tolerance_amount, amount.amount * settings.fee_tolerance_pct / 100)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def narration_hit(description: str, names: frozenset[str]) -> str | None:
    """A word that names the other account (nickname, bank, last four) found in a narration."""
    words = _words(description)
    for name in sorted(names):
        parts = _words(name)
        if parts and parts <= words:
            return name
    return None


def pair(outflow: Candidate, inflow: Candidate, settings: MatchSettings) -> Pairing | None:
    """The pairing of these two, or None when they can't be one transfer."""
    if outflow.account_id == inflow.account_id:
        return None
    if outflow.amount.currency != inflow.amount.currency:
        return None  # a currency exchange is proposed separately (F02 foreign currency)
    days = abs((outflow.date - inflow.date).days)
    if days > settings.window_days:
        return None
    difference = outflow.amount - inflow.amount
    fee: Money | None = None
    if difference.amount < 0:
        return None  # more arrived than left: not the same transfer
    if not difference.is_zero():
        if difference.amount > fee_limit(outflow.amount, settings):
            return None
        fee = difference
    reasons = [
        Reason(SAME_AMOUNT) if fee is None else Reason(FEE_DIFFERENCE, difference.as_string()),
        Reason(DAYS_APART, str(days)),
    ]
    shared = sorted(outflow.references & inflow.references)
    if shared:
        reasons.append(Reason(SAME_REFERENCE, shared[0]))
    hit = narration_hit(outflow.description, inflow.names) or narration_hit(
        inflow.description, outflow.names
    )
    if hit:
        reasons.append(Reason(NARRATION_MATCH, hit))
    if inflow.account_id in outflow.upi_accounts or outflow.account_id in inflow.upi_accounts:
        reasons.append(Reason(OWN_UPI_ID))
    return Pairing(outflow, inflow, fee, tuple(reasons))


def pair_all(
    outflows: Sequence[Candidate], inflows: Sequence[Candidate], settings: MatchSettings
) -> list[Pairing]:
    """Every possible pairing, in a stable order (date, then ids)."""
    found = [p for o in outflows for i in inflows if (p := pair(o, i, settings)) is not None]
    return sorted(found, key=lambda p: (p.outflow.date, p.inflow.date, str(p.key)))


def auto_link_allowed(pairing: Pairing, outflow_choices: int, inflow_choices: int) -> bool:
    """The one rule for linking without asking (FR-022, R8): each side's only candidate is the
    other, the amounts and currencies are equal, and both carry the same payment reference."""
    return (
        outflow_choices == 1
        and inflow_choices == 1
        and pairing.same_amount
        and pairing.outflow.amount.currency == pairing.inflow.amount.currency
        and bool(pairing.outflow.references & pairing.inflow.references)
    )


def decide(pairings: Sequence[Pairing]) -> list[Decision]:
    """Attach the ambiguity counts and the auto-link decision to each pairing."""
    per_outflow: dict[uuid.UUID, int] = {}
    per_inflow: dict[uuid.UUID, int] = {}
    for p in pairings:
        per_outflow[p.outflow.line_id] = per_outflow.get(p.outflow.line_id, 0) + 1
        per_inflow[p.inflow.line_id] = per_inflow.get(p.inflow.line_id, 0) + 1
    decisions = []
    for p in pairings:
        out_n, in_n = per_outflow[p.outflow.line_id], per_inflow[p.inflow.line_id]
        reasons = p.reasons + ((Reason(SOLE_CANDIDATE),) if out_n == 1 and in_n == 1 else ())
        shown = Pairing(p.outflow, p.inflow, p.fee_difference, reasons)
        decisions.append(Decision(shown, auto_link_allowed(p, out_n, in_n), out_n, in_n))
    return decisions
