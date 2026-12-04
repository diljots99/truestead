"""The forecast engine: `build_forecast(snapshot, parameters) -> Result` (research R2).

Pure and deterministic: no clock, no randomness, no database, no Django. Items are processed in a
total order; money is `Decimal` throughout.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from decimal import Decimal

from pfm.forecast.domain import calendar, savings, spending, suggestions
from pfm.forecast.domain import flags as flags_mod
from pfm.forecast.domain.format import money_text
from pfm.forecast.domain.model import (
    ENGINE_VERSION,
    ZERO,
    AccountState,
    Assumption,
    BalanceRow,
    ExpectedItem,
    Horizon,
    Parameters,
    Projected,
    Result,
    Snapshot,
    Warning,
    q2,
)
from pfm.forecast.domain.ranges import deltas

Series = dict[str, dict[dt.date, tuple[Decimal, Decimal, Decimal]]]


def _projected(item: ExpectedItem, day: dt.date, status: str) -> Projected:
    amount = item.amount if item.amount is not None else ZERO
    return Projected(
        item_date=day,
        account_id=item.account_id,
        direction=item.direction,
        amount=amount,
        low_amount=min(item.low_amount(), amount) if item.amount is not None else ZERO,
        high_amount=max(item.high_amount(), amount) if item.amount is not None else ZERO,
        exactness=item.exactness,
        status=status,
        source_kind=item.source_kind,
        source_ref=item.source_ref,
        label=item.label,
        commitment_class=item.commitment_class,
        expense_amount=item.expense_amount,
        income_amount=item.income_amount,
        period_months=item.period_months,
        is_salary=item.is_salary,
    )


def _order(item: Projected) -> tuple[object, ...]:
    return (
        item.item_date,
        item.account_id,
        item.source_kind,
        item.source_ref,
        item.direction,
        item.amount,
    )


def prepare_items(
    snapshot: Snapshot, tracked: set[str], end: dt.date
) -> tuple[list[Projected], list[Projected]]:
    """Known and unknown items on their projected dates (R4: overdue and late move to tomorrow)."""
    tomorrow = snapshot.as_of + dt.timedelta(days=1)
    known: list[Projected] = []
    unknown: list[Projected] = []
    for item in snapshot.items:
        if item.fulfilled or item.paid_early or item.account_id not in tracked:
            continue
        status = "expected"
        day = item.date
        if day <= snapshot.as_of:
            if day < snapshot.as_of:
                status = "late" if item.direction == "in" else "overdue"
            day = tomorrow
        if day > end:
            continue
        (unknown if item.amount is None else known).append(_projected(item, day, status))
    return sorted(known, key=_order), sorted(unknown, key=_order)


def _daily_series(
    accounts: Sequence[AccountState], items: Sequence[Projected], as_of: dt.date, end: dt.date
) -> Series:
    days = calendar.each_day(as_of + dt.timedelta(days=1), end)
    per: dict[str, dict[dt.date, tuple[Decimal, Decimal, Decimal]]] = {}
    moves: dict[tuple[str, dt.date], tuple[Decimal, Decimal, Decimal]] = {}
    for item in items:
        e, lo, hi = deltas(item)
        a, b, c = moves.get((item.account_id, item.item_date), (ZERO, ZERO, ZERO))
        moves[(item.account_id, item.item_date)] = (a + e, b + lo, c + hi)
    for account in accounts:
        assert account.balance is not None
        e = lo = hi = account.balance
        series = {}
        for day in days:
            de, dl, dh = moves.get((account.id, day), (ZERO, ZERO, ZERO))
            e, lo, hi = e + de, lo + dl, hi + dh
            series[day] = (e, lo, hi)
        per[account.id] = series
    return per


def _grid(as_of: dt.date, daily_end: dt.date, end: dt.date) -> list[tuple[dt.date, str]]:
    days = [(d, "day") for d in calendar.each_day(as_of + dt.timedelta(days=1), daily_end)]
    cursor = calendar.month_end(daily_end + dt.timedelta(days=1))
    while cursor < end:
        days.append((cursor, "month_end"))
        cursor = calendar.month_end(cursor + dt.timedelta(days=1))
    days.append((end, "month_end"))
    return days


def account_rows(
    series: Series, as_of: dt.date, daily_end: dt.date, end: dt.date
) -> list[BalanceRow]:
    rows = []
    for account_id in sorted(series):
        s = series[account_id]
        for day, grain in _grid(as_of, daily_end, end):
            e, lo, hi = s[day]
            lowest = None
            if grain == "month_end":
                lowest = min(s[d][0] for d in s if d.year == day.year and d.month == day.month)
            rows.append(BalanceRow("account", account_id, day, grain, e, lo, hi, lowest))
    return rows


def totals_from_rows(
    rows: Iterable[BalanceRow], accounts: Sequence[AccountState], basis: str
) -> list[BalanceRow]:
    """Household total in INR from per-account rows (R14). Used for the run and for a viewer's subset."""  # noqa: E501
    by_id = {a.id: a for a in accounts}
    series_name = "total_responsibility" if basis == "responsibility" else "total_legal"
    acc: dict[tuple[dt.date, str], list[Decimal]] = {}
    for row in rows:
        account = by_id.get(row.account_id or "")
        if row.series != "account" or account is None or account.rate_to_inr is None:
            continue
        share = account.responsibility_share if basis == "responsibility" else account.legal_share
        factor = share * account.rate_to_inr
        cell = acc.setdefault((row.day, row.granularity), [ZERO, ZERO, ZERO, ZERO])
        cell[0] += q2(row.expected * factor)
        cell[1] += q2(row.low * factor)
        cell[2] += q2(row.high * factor)
        if row.lowest_in_period is not None:
            cell[3] += q2(row.lowest_in_period * factor)
    out = []
    for (day, grain), (e, lo, hi, low_period) in sorted(acc.items()):
        out.append(
            BalanceRow(
                series_name,
                None,
                day,
                grain,
                e,
                lo,
                hi,
                low_period if grain == "month_end" else None,
            )
        )
    return out


def _horizons(
    rows: Sequence[BalanceRow], as_of: dt.date, parameters: Parameters
) -> tuple[Horizon, ...]:
    by_day = {r.day: r for r in rows if r.series == "total_responsibility"}
    targets = (
        ("d30", as_of + dt.timedelta(days=30)),
        ("d60", as_of + dt.timedelta(days=60)),
        ("d90", as_of + dt.timedelta(days=90)),
        ("m6", calendar.add_months(as_of, parameters.daily_months)),
        ("m12", calendar.add_months(as_of, parameters.total_months)),
    )
    return tuple(
        Horizon(key, day, by_day[day].expected, by_day[day].low, by_day[day].high)
        for key, day in targets
        if day in by_day
    )


def _stale(account: AccountState, as_of: dt.date, stale_days: int) -> bool:
    if account.is_cash:
        return (
            account.last_cash_count is None or (as_of - account.last_cash_count).days > stale_days
        )
    return (
        account.reconciled_through is None or (as_of - account.reconciled_through).days > stale_days
    )


def build_forecast(snapshot: Snapshot, parameters: Parameters) -> Result:
    as_of = snapshot.as_of
    daily_end = calendar.add_months(as_of, parameters.daily_months)
    end = calendar.add_months(as_of, parameters.total_months)
    warnings: list[Warning] = []
    assumptions: list[Assumption] = []

    tracked_accounts = []
    for account in sorted(snapshot.accounts, key=lambda a: a.id):
        if account.balance is None:
            warnings.append(
                Warning(
                    "not_tracked",
                    f"{account.name} has no known starting balance, so it is left out.",
                    account.id,
                )
            )
        else:
            tracked_accounts.append(account)
            assumptions.append(
                Assumption(
                    f"balance:{account.id}",
                    "starting_balance",
                    f"{account.name} starts at {money_text(account.balance, account.currency)} "
                    f"({'verified' if account.fact_status == 'verified' else 'derived'}).",
                    format(account.balance, "f"),
                    account.id,
                    account.as_of,
                )
            )
            if _stale(account, as_of, parameters.stale_days):
                warnings.append(
                    Warning(
                        "stale_balance",
                        f"{account.name} has no reconciled statement or count in the last "
                        f"{parameters.stale_days} days, so its balance may be out of date.",
                        account.id,
                    )
                )
            if account.rate_to_inr is None:
                warnings.append(
                    Warning(
                        "missing_rate",
                        f"No exchange rate for {account.currency}; {account.name} is left out of the INR total.",  # noqa: E501
                        account.id,
                    )
                )
            elif account.currency != "INR":
                assumptions.append(
                    Assumption(
                        f"rate:{account.currency}",
                        "held_constant",
                        f"{account.currency} is converted at {account.rate_to_inr} and held constant.",  # noqa: E501
                        format(account.rate_to_inr, "f"),
                    )
                )
    tracked = {a.id for a in tracked_accounts}

    items, unknown = prepare_items(snapshot, tracked, end)
    for item in unknown:
        warnings.append(
            Warning(
                "unknown_amount",
                f"{item.label} has no known amount, so it is not included.",
                item.account_id,
            )
        )
        assumptions.append(
            Assumption(
                f"excluded:{item.source_ref}",
                "excluded",
                f"{item.label} is not included: its amount is unknown.",
                "",
                item.source_ref,
            )
        )
    for item in items:
        kind = "income" if item.direction == "in" else "obligation"
        assumptions.append(
            Assumption(
                f"{kind}:{item.source_ref}:{item.item_date}",
                kind,
                f"{item.label} on {item.item_date:%d %b %Y}: {money_text(item.amount)}.",
                format(item.amount, "f"),
                item.source_ref,
                item.item_date,
            )
        )
    for module in snapshot.not_tracked:
        assumptions.append(
            Assumption(
                f"not_tracked:{module}",
                "not_tracked",
                f"{module} is not yet tracked, so it is not in this projection.",
                "",
                module,
            )
        )

    profile = spending.estimate(
        snapshot.spend_entries, snapshot.included_outliers, as_of, parameters
    )
    if profile.has_estimate:
        assumptions.append(
            Assumption(
                "spending_method",
                "spending_method",
                f"Everyday spending is the monthly median of the last {profile.months_used} complete months, split by category.",  # noqa: E501
                str(profile.months_used),
            )
        )
        spend_rows = [
            Projected(
                day,
                account,
                "out",
                amount,
                low,
                high,
                "estimated",
                "expected",
                "variable_spend",
                f"everyday:{account}",
                "Everyday spending",
                "everyday",
                amount,
                ZERO,
            )
            for day, account, amount, low, high in spending.daily_rows(profile, as_of, end)
            if account in tracked and amount > 0
        ]
        items = sorted([*items, *spend_rows], key=_order)
    else:
        warnings.append(
            Warning(
                "no_history",
                "Everyday spending is not included: there are fewer than 2 complete months of history.",  # noqa: E501
            )
        )

    series = _daily_series(tracked_accounts, items, as_of, end)
    rows = account_rows(series, as_of, daily_end, end)
    rows += totals_from_rows(rows, tracked_accounts, "responsibility")
    rows += totals_from_rows(rows, tracked_accounts, "legal")

    days = calendar.each_day(as_of + dt.timedelta(days=1), daily_end)
    expected = {a: {d: v[0] for d, v in s.items()} for a, s in series.items()}
    low_lines = {a: {d: v[1] for d, v in s.items() if d <= daily_end} for a, s in series.items()}
    found = flags_mod.detect(tracked_accounts, expected, items, days, parameters.salary_window_days)
    found = suggestions.suggest(found, tracked_accounts, low_lines, as_of, days)

    everyday12 = spending.monthly_totals(profile, as_of, end)
    everyday6 = spending.monthly_totals(profile, as_of, daily_end)
    months12 = savings.savings_months(items, everyday12, as_of, end)
    months6 = savings.savings_months(items, everyday6, as_of, daily_end)
    headline = _horizons(rows, as_of, parameters)
    liquid6 = next((h.expected for h in headline if h.key == "m6"), ZERO)
    return Result(
        as_of=as_of,
        engine_version=ENGINE_VERSION,
        items=tuple(items),
        unknown_items=tuple(unknown),
        balances=tuple(rows),
        flags=tuple(found),
        spending=profile.estimates,
        everyday_monthly=tuple(everyday12),
        disposable=savings.disposable(items, as_of, end),
        savings=months12,
        year_end=savings.year_end(months12, as_of, snapshot.actual_savings_ytd),
        position=savings.position(
            months6, daily_end, snapshot.net_worth, liquid6, snapshot.loan_outstanding_6m
        ),
        headline=headline,
        assumptions=tuple(assumptions),
        warnings=tuple(warnings),
    )
