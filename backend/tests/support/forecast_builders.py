"""Tiny builders for forecast snapshots (synthetic values only)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.forecast.domain.model import AccountState, ExpectedItem, Parameters, Snapshot, SpendEntry

D = dt.date
AS_OF = D(2026, 12, 2)
PARAMS = Parameters()


def dec(value: str | int) -> Decimal:
    return Decimal(str(value))


def acct(account_id: str, balance: str | int | None, **kw: Any) -> AccountState:
    return AccountState(
        id=account_id,
        name=kw.pop("name", account_id.upper()),
        currency=kw.pop("currency", "INR"),
        balance=None if balance is None else dec(balance),
        as_of=kw.pop("as_of", AS_OF),
        reconciled_through=kw.pop("reconciled_through", AS_OF),
        **kw,
    )


def item(
    day: dt.date,
    account: str,
    direction: str,
    amount: str | int | None,
    **kw: Any,
) -> ExpectedItem:
    value = None if amount is None else dec(amount)
    ref = kw.pop("source_ref", f"{kw.get('source_kind', 'recurring')}:{account}:{direction}")
    if value is not None and direction == "in":
        kw.setdefault("income_amount", value)
    if value is not None and direction == "out":
        kw.setdefault("expense_amount", value)
    for key in ("low", "high"):
        if kw.get(key) is not None:
            kw[key] = dec(kw[key])
    return ExpectedItem(
        date=day,
        account_id=account,
        direction=direction,
        amount=value,
        source_kind=kw.pop("source_kind", "recurring"),
        source_ref=ref,
        label=kw.pop("label", ref),
        **kw,
    )


def snap(accounts: list[AccountState], items: list[ExpectedItem], **kw: Any) -> Snapshot:
    return Snapshot(
        as_of=kw.pop("as_of", AS_OF),
        accounts=tuple(accounts),
        items=tuple(items),
        **kw,
    )


def spend_history(
    account: str = "a", per_month: str | int = 30000, months: int = 6, **kw: Any
) -> tuple[SpendEntry, ...]:
    """Two spends a month in one category, on varied weekdays, for the months before AS_OF."""
    out = []
    amount = dec(per_month)
    for n in range(1, months + 1):
        year, month = (2026, 12 - n) if 12 - n >= 1 else (2025, 12 - n + 12)
        out.append(
            SpendEntry(
                f"e{n}a",
                D(year, month, 3),
                "groceries",
                account,
                kw.get("funding", "liquid"),
                amount / 2,
            )
        )
        out.append(
            SpendEntry(
                f"e{n}b",
                D(year, month, 18),
                "groceries",
                account,
                kw.get("funding", "liquid"),
                amount / 2,
            )
        )
    return tuple(out)
