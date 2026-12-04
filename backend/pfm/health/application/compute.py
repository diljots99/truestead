"""Compute a score on read from the ports (T028): inputs, metrics, bands, weights, gaps."""

from __future__ import annotations

import datetime as dt
from calendar import monthrange
from dataclasses import dataclass, replace
from decimal import Decimal

from pfm.health.application import ports as p
from pfm.health.domain import gaps as gap_rules
from pfm.health.domain import metrics as m
from pfm.health.domain import metrics_optional as mo
from pfm.health.domain import scoring
from pfm.health.domain.defaults import METRIC_UNIT
from pfm.health.domain.types import (
    ALL_KEYS,
    Input,
    Key,
    Outcome,
    Reason,
    Settings,
    StaleAccount,
    Total,
    Unknown,
)

ZERO = Decimal(0)
Window = tuple[dt.date, dt.date]
WINDOW_MONTHS = 3
ESSENTIAL_MONTHS = 6
STALE_KEYS = (Key.SAVINGS, Key.DEBT, Key.LIQUIDITY)


@dataclass(frozen=True)
class Computed:
    q: p.Query
    total: Total
    settings: Settings
    is_month_to_date: bool
    gaps: dict[Key, gap_rules.Gap]
    window: tuple[dt.date, dt.date] | None


def is_month_end(day: dt.date) -> bool:
    return day.day == monthrange(day.year, day.month)[1]


def window_months(as_of: dt.date, count: int = WINDOW_MONTHS) -> list[str]:
    """The last `count` completed months at the date (the date's own month only at month-end)."""
    index = as_of.year * 12 + as_of.month - 1 - (0 if is_month_end(as_of) else 1)
    return [f"{(i // 12):04d}-{(i % 12) + 1:02d}" for i in range(index - count + 1, index + 1)]


def month_bounds(months: list[str]) -> tuple[dt.date, dt.date]:
    first, last = months[0], months[-1]
    start = dt.date(int(first[:4]), int(first[5:]), 1)
    end = dt.date(int(last[:4]), int(last[5:]), monthrange(int(last[:4]), int(last[5:]))[1])
    return start, end


def _unknown(key: Key, reason: Reason, *notes: str) -> Outcome:
    return Outcome(key, None, METRIC_UNIT[key], unknown=reason, notes=notes)


def _stale(stale: list[StaleAccount], key: Key) -> tuple[StaleAccount, ...]:
    return tuple(stale) if key in STALE_KEYS else ()


def _inr(
    key: str,
    label: str,
    value: Decimal | None,
    module: str,
    as_of: dt.date,
    held_by_other: bool = False,
) -> Input:
    status = "Derived" if value is not None else "Unknown"
    return Input(key, label, value, "inr", status, module, None, as_of, held_by_other)


def compute(q: p.Query, settings: Settings, ports: p.Ports | None = None) -> Computed:
    ports = ports or p.current()
    months = window_months(q.as_of)
    start, end = month_bounds(months)
    stale = ports.freshness.stale_accounts(q)
    flows = ports.cash_flow.monthly(q, months)
    emis = ports.debt.emis(q, months)
    outcomes = [
        _savings(flows, months, (start, end), stale),
        _debt(flows, emis, months, (start, end), stale),
        _liquidity(ports, q, emis, stale),
        _investments(ports.assets.totals(q), q),
        _utilisation(ports.card_utilisation.overall(q), q),
        _insurance(ports.insurance.cover(q), q),
        _credit_score(ports.credit_score.latest(q), q),
        _goals(ports.goals.progress(q), q),
    ]
    assert [o.key for o in outcomes] == list(ALL_KEYS)
    outcomes = [_fixed(o) for o in outcomes]
    total = scoring.score(outcomes, settings)
    found = {
        s.key: g
        for s in total.components
        if (g := gap_rules.gap(s, settings.bands[s.key])) is not None
    }
    return Computed(q, total, settings, not is_month_end(q.as_of), found, (start, end))


def _fixed(o: Outcome) -> Outcome:
    """Keep the exact metric for gap arithmetic; score from the 6-place metric that is stored, so
    a stored snapshot and a fresh computation always agree."""
    if o.metric is None:
        return o
    return replace(
        o,
        metric=scoring.round_half_up(o.metric, 6),
        gap_basis={**o.gap_basis, "metric": o.metric},
    )


def _savings(
    flows: list[p.MonthFlow] | Unknown,
    months: list[str],
    window: Window,
    stale: list[StaleAccount],
) -> Outcome:
    if isinstance(flows, Unknown):
        return _unknown(Key.SAVINGS, flows.reason)
    figures = [m.MonthFlowFigures(f.month, f.income, f.expenses) for f in flows]
    value = m.savings_rate(figures)
    income = sum((f.income for f in flows), ZERO)
    expenses = sum((f.expenses for f in flows), ZERO)
    notes = ("uncategorised_present",) if any(f.uncategorised > 0 for f in flows) else ()
    if isinstance(value, Reason):
        return Outcome(
            Key.SAVINGS,
            None,
            "ratio",
            unknown=value,
            window=window,
            stale=_stale(stale, Key.SAVINGS),
        )
    inputs = (
        _inr("income_3m", "Income, last 3 months", income, "dashboard", window[1]),
        _inr("expenses_3m", "Spending, last 3 months", expenses, "dashboard", window[1]),
    )
    return Outcome(
        Key.SAVINGS,
        value,
        "ratio",
        None,
        inputs,
        notes,
        window,
        _stale(stale, Key.SAVINGS),
        {"income_monthly": income / len(months)},
    )


def _debt(
    flows: list[p.MonthFlow] | Unknown,
    emis: p.Emis | Unknown,
    months: list[str],
    window: Window,
    stale: list[StaleAccount],
) -> Outcome:
    if isinstance(flows, Unknown):
        return _unknown(Key.DEBT, flows.reason)
    if isinstance(emis, Unknown):
        return _unknown(Key.DEBT, emis.reason)
    if emis.unknown_loans:
        return Outcome(
            Key.DEBT,
            None,
            "ratio",
            unknown=Reason.LOAN_EMI_UNKNOWN,
            window=window,
            stale=_stale(stale, Key.DEBT),
        )
    income = sum((f.income for f in flows), ZERO)
    due = sum((emis.due_by_month.get(mo_, ZERO) for mo_ in months), ZERO)
    value = m.debt_service_ratio(due, income)
    if isinstance(value, Reason):
        return Outcome(
            Key.DEBT, None, "ratio", unknown=value, window=window, stale=_stale(stale, Key.DEBT)
        )
    inputs = (
        _inr(
            "emi_3m",
            "Loan and card EMIs due, last 3 months",
            due,
            "loans",
            window[1],
            held_by_other=emis.held_by_other,
        ),
        _inr("income_3m", "Income, last 3 months", income, "dashboard", window[1]),
    )
    return Outcome(
        Key.DEBT,
        value,
        "ratio",
        None,
        inputs,
        (),
        window,
        _stale(stale, Key.DEBT),
        {"income_monthly": income / len(months)},
    )


def _liquidity(
    ports: p.Ports, q: p.Query, emis: p.Emis | Unknown, stale: list[StaleAccount]
) -> Outcome:
    tiers = ports.liquidity.tiers(q)
    if isinstance(tiers, Unknown):
        return _unknown(Key.LIQUIDITY, tiers.reason)
    if isinstance(emis, Unknown):
        return _unknown(Key.LIQUIDITY, emis.reason)
    if emis.unknown_loans:
        return _unknown(Key.LIQUIDITY, Reason.LOAN_EMI_UNKNOWN)
    essential = ports.essential.average(q, ESSENTIAL_MONTHS)
    notes: list[str] = []
    if essential is None:
        flows = ports.cash_flow.monthly(q, window_months(q.as_of, ESSENTIAL_MONTHS))
        if isinstance(flows, Unknown):
            return _unknown(Key.LIQUIDITY, flows.reason)
        monthly = sum((f.expenses for f in flows), ZERO) / len(flows)
        notes.append("all_expenses_used")
        label = "Average monthly spending (all categories), last 6 months"
    else:
        monthly = essential.average_monthly
        label = "Average essential spending, last 6 months"
    if tiers.unvalued_items:
        notes.append("unvalued_items_left_out")
    value = m.liquidity_months(
        tiers.available, tiers.accessible_with_notice, monthly, emis.current_monthly
    )
    if isinstance(value, Reason):
        return Outcome(
            Key.LIQUIDITY,
            None,
            "months",
            unknown=value,
            notes=tuple(notes),
            stale=_stale(stale, Key.LIQUIDITY),
        )
    inputs = (
        _inr(
            "available_now",
            "Money available now",
            tiers.available,
            "dashboard",
            q.as_of,
            held_by_other=tiers.held_by_other,
        ),
        _inr(
            "accessible_with_notice",
            "Money accessible with notice",
            tiers.accessible_with_notice,
            "dashboard",
            q.as_of,
        ),
        _inr("essential_spend_avg", label, monthly, "categorisation", q.as_of),
        _inr(
            "emi_monthly",
            "Current monthly EMIs",
            emis.current_monthly,
            "loans",
            q.as_of,
            held_by_other=emis.held_by_other,
        ),
    )
    basis = {
        "liquid_total": tiers.available + tiers.accessible_with_notice,
        "monthly_costs": monthly + emis.current_monthly,
    }
    return Outcome(
        Key.LIQUIDITY,
        value,
        "months",
        None,
        inputs,
        tuple(notes),
        None,
        _stale(stale, Key.LIQUIDITY),
        basis,
    )


def _investments(assets: p.Assets | Unknown, q: p.Query) -> Outcome:
    if isinstance(assets, Unknown):
        return _unknown(Key.INVESTMENTS, assets.reason)
    if assets.unvalued_investments:
        return _unknown(Key.INVESTMENTS, Reason.NO_INVESTMENT_VALUATIONS)
    notes = ("asset_types_not_covered",) if assets.uncovered_types else ()
    value = m.investment_share(assets.investments, assets.total_assets)
    if isinstance(value, Reason):
        return _unknown(Key.INVESTMENTS, value, *notes)
    inputs = (
        _inr(
            "investments_value",
            "Investments at market value",
            assets.investments,
            "investments",
            q.as_of,
            held_by_other=assets.held_by_other,
        ),
        _inr(
            "total_assets",
            "Total assets",
            assets.total_assets,
            "dashboard",
            q.as_of,
            held_by_other=assets.held_by_other,
        ),
    )
    return Outcome(
        Key.INVESTMENTS,
        value,
        "ratio",
        None,
        inputs,
        notes,
        None,
        (),
        {"investments": assets.investments, "total_assets": assets.total_assets},
    )


def _utilisation(card: p.CardUtilisation | Unknown, q: p.Query) -> Outcome:
    if isinstance(card, Unknown):
        return _unknown(Key.CREDIT_UTILISATION, card.reason)
    value = mo.utilisation(card.used, card.limit)
    if isinstance(value, Reason):
        return _unknown(Key.CREDIT_UTILISATION, value)
    inputs = (
        _inr("card_used", "Card balances", card.used, "cards", q.as_of),
        _inr("card_limit", "Card limits", card.limit, "cards", q.as_of),
    )
    return Outcome(
        Key.CREDIT_UTILISATION, value, "ratio", None, inputs, (), None, (), {"limit": card.limit}
    )


def _insurance(cover: p.InsuranceCover | Unknown, q: p.Query) -> Outcome:
    if isinstance(cover, Unknown):
        return _unknown(Key.INSURANCE_COVER, cover.reason)
    value = mo.insurance_cover(cover.cover, cover.target)
    if isinstance(value, Reason):
        return _unknown(Key.INSURANCE_COVER, value)
    inputs = (
        _inr("cover", "Cover in force", cover.cover, "insurance", q.as_of),
        _inr("cover_target", "Cover targets", cover.target, "insurance", q.as_of),
    )
    return Outcome(
        Key.INSURANCE_COVER, value, "ratio", None, inputs, (), None, (), {"target": cover.target}
    )


def _credit_score(reading: p.CreditScoreReading | Unknown, q: p.Query) -> Outcome:
    if isinstance(reading, Unknown):
        return _unknown(Key.CREDIT_SCORE, reading.reason)
    mapped = mo.credit_score(reading.score, reading.scale_min, reading.scale_max)
    if isinstance(mapped, Reason):
        return _unknown(Key.CREDIT_SCORE, mapped)
    notes = (
        ("report_older_than_12_months",) if mo.report_is_old(reading.report_date, q.as_of) else ()
    )
    inputs = (
        Input(
            "bureau_score",
            "Latest credit score",
            reading.score,
            "points",
            "Verified",
            "credit_score",
            None,
            reading.report_date,
        ),
    )
    return Outcome(Key.CREDIT_SCORE, mapped[0], "points", None, inputs, notes)


def _goals(status: p.GoalsStatus | Unknown, q: p.Query) -> Outcome:
    if isinstance(status, Unknown):
        return _unknown(Key.GOAL_PROGRESS, status.reason)
    value = mo.goal_progress(status.on_track, status.active)
    if isinstance(value, Reason):
        return _unknown(Key.GOAL_PROGRESS, value)
    inputs = (
        Input(
            "goals_on_track",
            "Goals on track or ahead",
            Decimal(status.on_track),
            "count",
            "Derived",
            "goals",
            None,
            q.as_of,
        ),
        Input(
            "goals_active",
            "Active goals",
            Decimal(status.active),
            "count",
            "Derived",
            "goals",
            None,
            q.as_of,
        ),
    )
    return Outcome(
        Key.GOAL_PROGRESS,
        value,
        "ratio",
        None,
        inputs,
        (),
        None,
        (),
        {"active": Decimal(status.active), "on_track": Decimal(status.on_track)},
    )
