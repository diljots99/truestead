"""BalanceService: balances, owner shares and INR values, always computed on read (R12, T037).

Nothing is stored. An account whose opening balance is not known shows `Unknown`, never zero, and
is left out of totals, which then say they are incomplete.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.accounts.domain.shares import Share, allocate_balance, held_by_others, my_pct
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.money import Money
from pfm.ledger.application import accounts_port

CARD = FinancialAccount.Type.CREDIT_CARD


def money_json(money: Money | None) -> dict[str, str] | None:
    return None if money is None else {"amount": money.as_string(), "currency": money.currency}


def nature_of(account: FinancialAccount, balance: Money) -> str:
    """Owned or owed, in plain words. A card with money in credit is `owed_to_me` (FR-005)."""
    if account.type in (CARD, FinancialAccount.Type.LOAN):
        return "owed" if balance.amount >= 0 else "owed_to_me"
    return "owned" if balance.amount >= 0 else "owed"


def inr_value(account: FinancialAccount, balance: Money, day: dt.date) -> Money | None:
    """The balance in rupees. INR accounts are their own value; foreign currencies need a rate
    (filled in with the rates feature, so until then they show Unknown)."""
    return balance if balance.currency == "INR" else None


@dataclass(frozen=True)
class Figures:
    balance: Money | None
    status: str
    nature: str | None
    my_share: Money | None
    my_pct: Decimal | None
    basis: str
    held_by_others: bool
    inr_value: Money | None
    my_inr_value: Money | None
    allocation: list[dict[str, Any]]


def compute(
    account: FinancialAccount,
    balance: Money,
    shares: Sequence[Share],
    viewer: uuid.UUID | None,
    basis: str,
    day: dt.date,
    names: dict[uuid.UUID, str],
) -> Figures:
    if not account.opening_balance_known:
        return Figures(
            None, "Unknown", None, None, None, basis, held_by_others(shares, viewer), None, None, []
        )
    allocation = allocate_balance(balance, shares, basis) if shares else None
    mine = allocation.amounts.get(viewer) if allocation and viewer else None
    pct = my_pct(shares, viewer, basis) if shares else None
    in_inr = inr_value(account, balance, day)
    return Figures(
        balance=balance,
        status="Inferred",
        nature=nature_of(account, balance),
        my_share=mine if mine is not None else (Money.zero(balance.currency) if shares else None),
        my_pct=pct,
        basis=basis,
        held_by_others=held_by_others(shares, viewer),
        inr_value=in_inr,
        my_inr_value=inr_value(account, mine, day) if mine is not None else None,
        allocation=[
            {
                "person_id": str(person),
                "display_name": names.get(person, "Former person"),
                "pct": f"{allocation.pcts[person].normalize():f}",
                "amount": money_json(amount),
            }
            for person, amount in allocation.amounts.items()
        ]
        if allocation
        else [],
    )


def figures_json(figures: Figures) -> dict[str, Any]:
    return {
        "balance": money_json(figures.balance),
        "balance_status": figures.status,
        "nature": figures.nature,
        "my_share": money_json(figures.my_share),
        "my_pct": f"{figures.my_pct.normalize():f}" if figures.my_pct is not None else None,
        "basis": figures.basis,
        "held_by_others": figures.held_by_others,
        "inr_value": money_json(figures.inr_value),
        "my_inr_value": money_json(figures.my_inr_value),
        "rate": None,
    }


def balances_for(accounts: Sequence[FinancialAccount], day: dt.date) -> dict[uuid.UUID, Money]:
    """Balance by ledger account id, for many accounts in one query."""
    return accounts_port.balances([a.ledger_account_id for a in accounts], day)


def totals(rows: Sequence[tuple[FinancialAccount, Figures]]) -> dict[str, Any]:
    """INR totals of "my" figures. Accounts with an Unknown balance or no INR value are left out and
    named, and the totals say they are incomplete."""
    assets = Decimal(0)
    liabilities = Decimal(0)
    excluded: list[str] = []
    for account, figures in rows:
        if figures.my_inr_value is None:
            if figures.balance is None or figures.inr_value is None:
                excluded.append(str(account.id))
            continue
        amount = figures.my_inr_value.amount
        if account.type in (CARD, FinancialAccount.Type.LOAN):
            liabilities += amount
        else:
            assets += amount
    return {
        "my_assets": money_json(Money(assets, "INR")),
        "my_liabilities": money_json(Money(liabilities, "INR")),
        "incomplete": bool(excluded),
        "excluded_account_ids": excluded,
    }
