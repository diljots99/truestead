"""Posting templates: one per accounting event (data-model.md "Posting templates", Principle VII).

A template turns a plain-language event into balanced journal lines. Templates know account ids
and currencies, never the database.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pfm.common.money import Money
from pfm.ledger.domain.entries import Line, Side, reversal_lines


@dataclass(frozen=True)
class AccountRef:
    id: uuid.UUID
    currency: str
    type: str  # asset | liability | equity | income | expense


TemplateFn = Callable[..., tuple[Line, ...]]
_REGISTRY: dict[str, TemplateFn] = {}


def template(kind: str) -> Callable[[TemplateFn], TemplateFn]:
    def register(fn: TemplateFn) -> TemplateFn:
        if kind in _REGISTRY:
            raise ValueError(f"Template {kind!r} already registered")
        _REGISTRY[kind] = fn
        return fn

    return register


def get_template(kind: str) -> TemplateFn:
    try:
        return _REGISTRY[kind]
    except KeyError as exc:
        raise ValueError(f"No posting template for {kind!r}") from exc


def registered_kinds() -> list[str]:
    return sorted(_REGISTRY)


def _line(account: AccountRef, side: Side, amount: Money, **extra: Any) -> Line:
    return Line(
        account_id=account.id, side=side, amount=amount, account_currency=account.currency, **extra
    )


@template("expense")
def expense(
    *,
    amount: Money,
    expense_account: AccountRef,
    paid_from: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """D expense account (+ category tag) / C the asset or liability account paid from."""
    if expense_account.type != "expense":
        raise ValueError("Expense must post to an expense account")
    if paid_from.type not in ("asset", "liability"):
        raise ValueError("Expenses are paid from an asset or liability account")
    return (
        _line(expense_account, Side.DEBIT, amount, category_id=category_id, memo=memo),
        _line(paid_from, Side.CREDIT, amount),
    )


@template("income")
def income(
    *,
    amount: Money,
    income_account: AccountRef,
    received_into: AccountRef,
    category_id: uuid.UUID | None = None,
    memo: str = "",
) -> tuple[Line, ...]:
    """D the asset account received into / C income account (+ category tag)."""
    if income_account.type != "income":
        raise ValueError("Income must post to an income account")
    if received_into.type not in ("asset", "liability"):
        raise ValueError("Income is received into an asset or liability account")
    return (
        _line(received_into, Side.DEBIT, amount),
        _line(income_account, Side.CREDIT, amount, category_id=category_id, memo=memo),
    )


@template("reversal")
def reversal(*, lines: tuple[Line, ...]) -> tuple[Line, ...]:
    """Every original line with its side flipped (FR-007)."""
    return reversal_lines(lines)


@template("reclassification")
def reclassification(*, line: Line, to_account: AccountRef) -> tuple[Line, ...]:
    """The old account takes the opposite side; the new account takes the original side."""
    if to_account.currency != line.account_currency:
        raise ValueError("The new account must use the line's currency")
    flip = Side.CREDIT if line.side is Side.DEBIT else Side.DEBIT
    return (
        _line(AccountRef(line.account_id, line.account_currency, ""), flip, line.amount),
        _line(to_account, line.side, line.amount),
    )
