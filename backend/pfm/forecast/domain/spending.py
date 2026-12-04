"""Everyday-spending estimate (research R5): per-category medians, outliers, weekday profile.

Liquid-funded spending drives the cash allowance. Card-funded spending is estimated separately and
only counts towards savings, because card purchases reach the bank through the card bill.
"""

from __future__ import annotations

import datetime as dt
import statistics
from dataclasses import dataclass
from decimal import Decimal

from pfm.common.allocation import allocate
from pfm.common.money import Money
from pfm.forecast.domain import calendar
from pfm.forecast.domain.model import (
    ZERO,
    Parameters,
    SpendEntry,
    SpendingEstimate,
    q2,
)

MIN_MONTHS = 2


@dataclass(frozen=True)
class Profile:
    """The outcome of the estimate: rows, weekday weights, account shares, months used."""

    estimates: tuple[SpendingEstimate, ...]
    weekday_weights: tuple[Decimal, ...]  # Monday..Sunday, sums to 1
    account_shares: tuple[tuple[str, Decimal], ...]  # liquid spending per account, after outliers
    months_used: int

    @property
    def has_estimate(self) -> bool:
        return self.months_used >= MIN_MONTHS and bool(self.estimates)

    def totals(self, funding: str) -> tuple[Decimal, Decimal, Decimal]:
        rows = [e for e in self.estimates if e.funding == funding]
        return (
            sum((e.typical_monthly for e in rows), ZERO),
            sum((e.low_monthly for e in rows), ZERO),
            sum((e.high_monthly for e in rows), ZERO),
        )


def history_months(as_of: dt.date, count: int) -> list[str]:
    """The `count` complete calendar months before the month of `as_of`, oldest first."""
    first = as_of.replace(day=1)
    return [calendar.month_key(calendar.add_months(first, -n)) for n in range(count, 0, -1)]


def _median(values: list[Decimal]) -> Decimal:
    return q2(statistics.median(values))


def estimate(
    entries: tuple[SpendEntry, ...],
    included_outliers: tuple[str, ...],
    as_of: dt.date,
    parameters: Parameters,
) -> Profile:
    window = set(history_months(as_of, parameters.spend_history_months))
    inside = [e for e in entries if calendar.month_key(e.date) in window]
    months = sorted({calendar.month_key(e.date) for e in inside})
    if len(months) < MIN_MONTHS:
        return Profile((), (), (), len(months))

    groups: dict[tuple[str, str], list[SpendEntry]] = {}
    for entry in inside:
        groups.setdefault((entry.category_id, entry.funding), []).append(entry)

    rows: list[SpendingEstimate] = []
    kept: list[SpendEntry] = []
    for (category, funding), group in sorted(groups.items()):
        raw = [
            sum((e.amount for e in group if calendar.month_key(e.date) == m), ZERO) for m in months
        ]
        threshold = parameters.outlier_multiple * statistics.median(raw)
        outliers = [e for e in group if threshold > 0 and e.amount > threshold]
        counted_back = [e for e in outliers if e.entry_id in included_outliers]
        removed = [e for e in outliers if e.entry_id not in included_outliers]
        removed_ids = {e.entry_id for e in removed}
        remaining = [e for e in group if e.entry_id not in removed_ids]
        monthly = [
            sum((e.amount for e in remaining if calendar.month_key(e.date) == m), ZERO)
            for m in months
        ]
        rows.append(
            SpendingEstimate(
                category_id=category,
                funding=funding,
                months_used=len(months),
                typical_monthly=_median(monthly),
                low_monthly=min(monthly),
                high_monthly=max(monthly),
                outlier_entry_ids=tuple(sorted(removed_ids)),
                included_outlier_entry_ids=tuple(sorted(e.entry_id for e in counted_back)),
            )
        )
        kept.extend(e for e in remaining if funding == "liquid")

    weekday_totals = [ZERO] * 7
    account_totals: dict[str, Decimal] = {}
    for entry in kept:
        weekday_totals[entry.date.weekday()] += entry.amount
        account_totals[entry.account_id] = account_totals.get(entry.account_id, ZERO) + entry.amount
    grand = sum(weekday_totals, ZERO)
    weights = (
        tuple(w / grand for w in weekday_totals)
        if grand > 0
        else tuple(Decimal(1) / 7 for _ in range(7))
    )
    shares = tuple(sorted((a, t) for a, t in account_totals.items() if t > 0))
    return Profile(tuple(rows), weights, shares, len(months))


def _fraction(
    profile: Profile, days: list[dt.date], month_days: int, year: int, month: int
) -> Decimal:
    whole = sum(
        (
            profile.weekday_weights[dt.date(year, month, d).weekday()]
            for d in range(1, month_days + 1)
        ),
        ZERO,
    )
    part = sum((profile.weekday_weights[d.weekday()] for d in days), ZERO)
    return part / whole if whole > 0 else ZERO


def month_amounts(
    profile: Profile, as_of: dt.date, end: dt.date
) -> list[tuple[str, dt.date, list[dt.date], Decimal]]:
    """For each month from the one holding `as_of` to `end`: (key, start, days, share).

    The share is the portion of a whole month's allowance that falls on the projected days (the
    current month keeps only what is left of it; spend to date is already in the balance).
    """
    out = []
    cursor = as_of.replace(day=1)
    while cursor <= end:
        last = calendar.month_end(cursor)
        days = [d for d in calendar.each_day(cursor, min(last, end)) if d > as_of]
        if days:
            share = _fraction(profile, days, last.day, cursor.year, cursor.month)
            out.append((calendar.month_key(cursor), cursor, days, share))
        cursor = calendar.add_months(cursor, 1)
    return out


def _split(amount: Decimal, weights: list[Decimal]) -> list[Decimal]:
    if amount <= 0:
        return [ZERO] * len(weights)
    return [p.amount for p in allocate(Money(amount), weights).parts]


def daily_rows(
    profile: Profile, as_of: dt.date, end: dt.date
) -> list[tuple[dt.date, str, Decimal, Decimal, Decimal]]:
    """One row per account per day: (day, account, amount, low, high). Sums to the month's amount."""  # noqa: E501
    if not profile.has_estimate or not profile.account_shares:
        return []
    typical, low, high = profile.totals("liquid")
    accounts = [a for a, _ in profile.account_shares]
    account_weights = [t for _, t in profile.account_shares]
    rows: list[tuple[dt.date, str, Decimal, Decimal, Decimal]] = []
    for _key, _start, days, share in month_amounts(profile, as_of, end):
        day_weights = [profile.weekday_weights[d.weekday()] for d in days]
        by_kind = []
        for total in (typical, low, high):
            per_day = _split(q2(total * share), day_weights)
            by_kind.append([_split(day_amount, account_weights) for day_amount in per_day])
        for i, day in enumerate(days):
            for j, account in enumerate(accounts):
                amount = by_kind[0][i][j]
                rows.append(
                    (
                        day,
                        account,
                        amount,
                        min(by_kind[1][i][j], amount),
                        max(by_kind[2][i][j], amount),
                    )
                )
    return rows


def monthly_totals(
    profile: Profile, as_of: dt.date, end: dt.date
) -> list[tuple[str, str, Decimal, Decimal, Decimal]]:
    """(month, funding, typical, low, high) of everyday spending on the projected days."""
    if not profile.has_estimate:
        return []
    out = []
    for key, _start, _days, share in month_amounts(profile, as_of, end):
        for funding in ("liquid", "card"):
            typical, low, high = profile.totals(funding)
            if typical or low or high:
                out.append((key, funding, q2(typical * share), q2(low * share), q2(high * share)))
    return out
