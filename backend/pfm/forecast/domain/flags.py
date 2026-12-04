"""Breach runs, cause, shortfall, surplus accounts and the salary-window rule (research R8)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.forecast.domain import calendar
from pfm.forecast.domain.model import ZERO, AccountState, Flag, Projected


def threshold_on(account: AccountState, day: dt.date) -> Decimal:
    return max(ZERO, account.minimum_on(day))


def _cause(items: Sequence[Projected], account_id: str, day: dt.date) -> tuple[str, str, Decimal]:
    outflows = [
        i
        for i in items
        if i.account_id == account_id and i.item_date == day and i.direction == "out"
    ]
    if not outflows:
        return "", "Opening balance", ZERO
    top = max(outflows, key=lambda i: (i.amount, i.source_ref))
    return top.source_ref, top.label, top.amount


def _runs(
    days: Sequence[dt.date], series: dict[dt.date, Decimal], account: AccountState
) -> list[list[dt.date]]:
    runs: list[list[dt.date]] = []
    current: list[dt.date] = []
    for day in days:
        if series[day] < threshold_on(account, day):
            current.append(day)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def detect(
    accounts: Sequence[AccountState],
    expected: dict[str, dict[dt.date, Decimal]],
    items: Sequence[Projected],
    days: Sequence[dt.date],
    salary_window_days: int,
) -> list[Flag]:
    """Flags for every breach run inside `days`, without suggestions (see suggestions.py)."""
    by_id = {a.id: a for a in accounts}
    flags: list[Flag] = []
    for account in accounts:
        series = expected[account.id]
        salary_days = [
            i.item_date
            for i in items
            if i.account_id == account.id and i.is_salary and i.direction == "in"
        ]
        for run in _runs(days, series, account):
            if salary_days and all(
                any(calendar.within_window(d, s, salary_window_days) for s in salary_days)
                for d in run
            ):
                continue  # the dip sits inside the usual salary-timing window (FR-012)
            lowest_day = min(run, key=lambda d: (series[d], d))
            lowest = series[lowest_day]
            threshold = threshold_on(account, lowest_day)
            ref, label, amount = _cause(items, account.id, run[0])
            surplus = tuple(
                sorted(
                    (other.id, expected[other.id][run[0]] - threshold_on(other, run[0]))
                    for other in accounts
                    if other.id != account.id
                    and other.currency == by_id[account.id].currency
                    and other.id in expected
                    and expected[other.id][run[0]] - threshold_on(other, run[0]) > 0
                )
            )
            flags.append(
                Flag(
                    account_id=account.id,
                    kind="negative" if lowest < 0 else "below_minimum",
                    first_breach_date=run[0],
                    last_breach_date=run[-1],
                    shortfall=threshold - lowest,
                    lowest_balance=lowest,
                    threshold=threshold,
                    cause_source_ref=ref,
                    cause_label=label,
                    cause_amount=amount,
                    surplus_accounts=surplus,
                )
            )
    return sorted(flags, key=lambda f: (f.first_breach_date, f.account_id))
