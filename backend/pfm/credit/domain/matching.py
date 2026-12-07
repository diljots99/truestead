"""Cross-check matching (research R6): conservative, explainable, never silent on a tie.

`match_account` compares one report account with the platform's candidate pool and returns
`matched`, `possible_match` or `unknown` with the evidence that produced it. A wrong silent match
would hide an unknown loan, so ties and weak evidence always become `possible_match`.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Candidate:
    """A platform record the report account could be (supplied through the port)."""

    kind: str  # RecordRef kind: loan, credit_card, credit_line, financial_account
    id: str
    display_name: str
    institution_code: str | None
    platform_kind: str | None
    last4: str | None
    open_date: dt.date | None
    amount: Decimal | None  # sanctioned amount or limit
    closed: bool = False
    close_date: dt.date | None = None


@dataclass(frozen=True)
class AccountFacts:
    institution_code: str | None
    platform_kind: str | None
    last4: str | None
    open_date: dt.date | None
    amount: Decimal | None  # sanctioned amount or limit as printed
    closed: bool = False


@dataclass(frozen=True)
class Evidence:
    point: str  # lender, type, last_digits, open_date, amount, status
    strength: str  # strong, weak, none
    detail: str

    def as_json(self) -> dict[str, str]:
        return {"point": self.point, "strength": self.strength, "detail": self.detail}


@dataclass(frozen=True)
class MatchResult:
    state: str  # matched, possible_match, unknown
    candidate: Candidate | None  # set only when matched
    candidates: tuple[Candidate, ...]  # the viable ones, listed never picked, when possible
    evidence: tuple[Evidence, ...]  # evidence for the matched or best candidate


def _points(acct: AccountFacts, cand: Candidate) -> tuple[list[Evidence], int, int]:
    ev: list[Evidence] = []
    strong = weak = 0
    if acct.last4 and cand.last4:
        if acct.last4 == cand.last4:
            ev.append(Evidence("last_digits", "strong", f"last digits {acct.last4} agree"))
            strong += 1
        else:
            ev.append(Evidence("last_digits", "none", "last digits differ"))
    if acct.open_date and cand.open_date:
        gap = abs((acct.open_date - cand.open_date).days)
        if gap == 0:
            ev.append(Evidence("open_date", "strong", "open dates are equal"))
            strong += 1
        elif gap <= 31:
            ev.append(Evidence("open_date", "weak", f"open dates are {gap} days apart"))
            weak += 1
        else:
            ev.append(Evidence("open_date", "none", f"open dates are {gap} days apart"))
    if acct.amount and cand.amount:
        if acct.amount == cand.amount:
            ev.append(Evidence("amount", "strong", "sanctioned amount or limit is equal"))
            strong += 1
        elif abs(acct.amount - cand.amount) <= cand.amount * Decimal("0.01"):
            ev.append(Evidence("amount", "weak", "sanctioned amount or limit is within 1%"))
            weak += 1
        else:
            ev.append(Evidence("amount", "none", "sanctioned amount or limit differs"))
    ev.append(
        Evidence(
            "status",
            "none",
            "both open or both closed" if acct.closed == cand.closed else "open on one side only",
        )
    )
    return ev, strong, weak


def _strong_enough(acct: AccountFacts, ev: list[Evidence], strong: int, weak: int) -> bool:
    if not acct.last4:  # the bureau masks the whole number: date and amount must both be strong
        by_point = {e.point: e.strength for e in ev}
        return by_point.get("open_date") == "strong" and by_point.get("amount") == "strong"
    last4_strong = any(e.point == "last_digits" and e.strength == "strong" for e in ev)
    return strong >= 2 or (last4_strong and weak >= 1)


def match_account(acct: AccountFacts, candidates: list[Candidate]) -> MatchResult:
    lender_known = acct.institution_code is not None
    viable: list[tuple[Candidate, list[Evidence], int, int]] = []
    for cand in candidates:
        lender_ok = lender_known and cand.institution_code == acct.institution_code
        type_ok = acct.platform_kind is not None and cand.platform_kind == acct.platform_kind
        ev, strong, weak = _points(acct, cand)
        if lender_ok:
            if strong + weak >= 1:
                viable.append((cand, ev, strong, weak))
        elif not lender_known and type_ok and strong + weak >= 2 and strong >= 1:
            # An unresolved lender name needs real evidence before it is even offered.
            viable.append((cand, ev, strong, weak))
    if not viable:
        return MatchResult("unknown", None, (), ())
    ordered = sorted(viable, key=lambda v: (-v[2], -v[3], v[0].id))
    listed = tuple(v[0] for v in ordered)
    if len(viable) == 1:
        cand, ev, strong, weak = viable[0]
        lender_ok = lender_known and cand.institution_code == acct.institution_code
        type_ok = acct.platform_kind is not None and cand.platform_kind == acct.platform_kind
        lender_ev = Evidence(
            "lender",
            "strong" if lender_ok else "none",
            "lender resolves to the same institution" if lender_ok else "lender name not resolved",
        )
        type_ev = Evidence(
            "type",
            "strong" if type_ok else "none",
            "account type agrees" if type_ok else "account type not mapped or different",
        )
        full = [lender_ev, type_ev, *ev]
        if lender_ok and type_ok and _strong_enough(acct, ev, strong, weak):
            return MatchResult("matched", cand, listed, tuple(full))
        return MatchResult("possible_match", None, listed, tuple(full))
    cand, ev, _s, _w = ordered[0]
    return MatchResult("possible_match", None, listed, tuple(ev))
