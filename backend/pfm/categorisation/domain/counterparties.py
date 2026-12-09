"""Roles, association kinds and balances for counterparty people (spec 024). Pure."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

MAX_ROLES = 12
MAX_ROLE_LENGTH = 40

# Kinds that move the balance with a person, and the sign each gives ("they owe you" is positive).
BALANCE_KINDS: dict[str, int] = {"lent": 1, "repaid_by_me": 1, "repaid_to_me": -1, "borrowed": -1}
OTHER_KINDS = ("shared_cost", "gift", "rent", "household_help", "business", "other")
KINDS = (*BALANCE_KINDS, *OTHER_KINDS)


def normalise_roles(roles: Iterable[str]) -> list[str]:
    """Trimmed, lower case, spaces collapsed, no blanks, no repeats, in the order given."""
    seen: list[str] = []
    for role in roles:
        cleaned = " ".join(str(role).lower().split())
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def roles_problem(roles: Sequence[str]) -> str | None:
    """What is wrong with a list of normalised roles, in plain words, or None."""
    if len(roles) > MAX_ROLES:
        return f"Use at most {MAX_ROLES} roles for one person."
    if any(len(r) > MAX_ROLE_LENGTH for r in roles):
        return f"A role can be at most {MAX_ROLE_LENGTH} characters."
    return None


def balance_delta(kind: str, amount: Decimal) -> Decimal:
    """What one association does to the balance: zero for kinds that do not move it."""
    return BALANCE_KINDS.get(kind, 0) * amount


def has_balance_role(roles: Iterable[str]) -> bool:
    return any(r in {"lender", "borrower"} for r in roles)


@dataclass(frozen=True)
class BalanceRow:
    key: str
    date: str
    kind: str
    amount: Decimal


def running_balance(rows: Sequence[BalanceRow]) -> list[tuple[BalanceRow, Decimal]]:
    """Each balance-moving row with the total after it, oldest first (date, then key)."""
    total = Decimal("0")
    out: list[tuple[BalanceRow, Decimal]] = []
    for row in sorted(rows, key=lambda r: (r.date, r.key)):
        delta = balance_delta(row.kind, row.amount)
        if delta == 0:
            continue
        total += delta
        out.append((row, total))
    return out


def portions_fit(entry_amount: Decimal, portions: Iterable[Decimal | None]) -> bool:
    """True when the parts named add up to no more than the entry; a blank part is all of it."""
    named = [p for p in portions if p is not None]
    blanks = sum(1 for p in portions if p is None)
    if blanks and (named or blanks > 1):
        return False  # "all of it" cannot share the entry with anything else
    return sum(named, Decimal("0")) <= entry_amount
