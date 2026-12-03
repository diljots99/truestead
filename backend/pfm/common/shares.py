"""Holder and responsibility shares (pure; F02 research R3, shared with F06 by research R10).

Each account has versions of its share set, effective from a date. Two percentages are kept per
person: the legal share (whose name it is in) and the responsibility share (who bears it). Each
set must add up to exactly 100. "My" figures use responsibility by default; the legal view is
there on request. Amounts are split with the largest-remainder allocator, so the parts always add
up to the balance to the paisa.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money

HUNDRED = Decimal(100)
BASES = ("responsibility", "legal")


class ShareError(ValueError):
    """The share set is not acceptable. `code` and `details` go to the API problem."""

    code = "invalid_shares"

    def __init__(self, message: str, **details: object) -> None:
        super().__init__(message)
        self.details = details


class SharesNot100(ShareError):
    code = "shares_not_100"


@dataclass(frozen=True)
class Share:
    person_id: uuid.UUID
    legal_pct: Decimal
    responsibility_pct: Decimal

    def pct(self, basis: str) -> Decimal:
        return self.legal_pct if basis == "legal" else self.responsibility_pct


@dataclass(frozen=True)
class ShareVersion:
    effective_from: dt.date
    shares: tuple[Share, ...]


@dataclass(frozen=True)
class Allocation:
    """Each person's amount on one basis, and who received an extra paisa to make it add up."""

    amounts: dict[uuid.UUID, Money]
    pcts: dict[uuid.UUID, Decimal]
    adjusted_people: tuple[uuid.UUID, ...]


def with_default_responsibility(
    raw: Sequence[tuple[uuid.UUID, Decimal, Decimal | None]],
) -> tuple[Share, ...]:
    """Responsibility defaults to the legal share when it is not given (FR-007)."""
    return tuple(
        Share(person, legal, legal if responsibility is None else responsibility)
        for person, legal, responsibility in raw
    )


def _describe(total: Decimal) -> str:
    gap = HUNDRED - total
    amount = f"{abs(gap).normalize():f}"
    return (
        f"They add up to {total.normalize():f}%: add the missing {amount}%."
        if gap > 0
        else f"They add up to {total.normalize():f}%: take off the extra {amount}%."
    )


def validate_shares(shares: Sequence[Share]) -> None:
    """Both sets add up to 100 exactly; no one twice; each between 0 and 100; someone holds it."""
    if not shares:
        raise ShareError("Add at least one holder.")
    people = [s.person_id for s in shares]
    if len(set(people)) != len(people):
        raise ShareError("Each person can appear only once in a share set.")
    for share in shares:
        for pct in (share.legal_pct, share.responsibility_pct):
            if not Decimal(0) <= pct <= HUNDRED:
                raise ShareError("A share must be between 0% and 100%.")
    if not any(s.legal_pct > 0 for s in shares):
        raise ShareError("At least one person must legally hold the account.")
    for basis, label in (
        ("legal", "Legal holder shares"),
        ("responsibility", "Responsibility shares"),
    ):
        total = sum((s.pct(basis) for s in shares), Decimal(0))
        if total != HUNDRED:
            raise SharesNot100(
                f"{label} must add up to 100%. {_describe(total)}",
                basis=basis,
                total=f"{total.normalize():f}",
                difference=f"{(HUNDRED - total).normalize():f}",
            )


def shares_on(versions: Sequence[ShareVersion], day: dt.date) -> ShareVersion | None:
    """The version valid on a date: the latest one effective on or before it (FR-008)."""
    valid = [v for v in versions if v.effective_from <= day]
    return max(valid, key=lambda v: v.effective_from) if valid else None


def allocate_balance(balance: Money, shares: Sequence[Share], basis: str) -> Allocation:
    """Split a balance across people on a basis; the parts add up to the balance exactly (SC-006)
    and each is within one paisa of its exact share."""
    if basis not in BASES:
        raise ShareError(f"The basis is responsibility or legal, not {basis!r}.")
    weights = [s.pct(basis) for s in shares]
    negative = balance.amount < 0
    size = Money(-balance.amount, balance.currency) if negative else balance
    result = allocate_fairly(size, weights)
    parts = [Money(-p.amount, balance.currency) if negative else p for p in result.parts]
    return Allocation(
        {s.person_id: part for s, part in zip(shares, parts, strict=True)},
        {s.person_id: s.pct(basis) for s in shares},
        tuple(shares[i].person_id for i in result.adjusted_indexes),
    )


def held_by_others(shares: Sequence[Share], viewer: uuid.UUID | None) -> bool:
    """True when the viewer has no legal share: it is in someone else's name (FR-009)."""
    return not any(s.person_id == viewer and s.legal_pct > 0 for s in shares)


def my_pct(shares: Sequence[Share], viewer: uuid.UUID | None, basis: str) -> Decimal:
    return sum((s.pct(basis) for s in shares if s.person_id == viewer), Decimal(0))
