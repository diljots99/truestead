"""The module's public interface for F07, F08, F12 and F13 (research R16).

Every DTO carries its assumptions and range and the label "projection".
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.forecast.application import runs
from pfm.forecast.domain import model as m


@dataclass(frozen=True)
class ProjectionPoint:
    day: dt.date
    expected: Decimal
    low: Decimal
    high: Decimal
    assumptions: tuple[str, ...]
    run_id: str
    label: str = "projection"


@dataclass(frozen=True)
class FlagInfo:
    account_id: str
    kind: str
    first_breach_date: dt.date
    shortfall: Decimal
    assumptions: tuple[str, ...]
    label: str = "projection"


@dataclass(frozen=True)
class PositionInfo:
    horizon: dt.date
    net_worth: Decimal | None
    net_worth_low: Decimal | None
    net_worth_high: Decimal | None
    liquid_money: Decimal
    loan_outstanding: Decimal | None
    assumptions: tuple[str, ...]
    run_id: str
    label: str = "projection"


@dataclass(frozen=True)
class YearEndInfo:
    fy_end: dt.date
    actual: Decimal | None
    projected: Decimal
    projected_low: Decimal
    projected_high: Decimal
    total: Decimal | None
    assumptions: tuple[str, ...]
    run_id: str
    label: str = "projection"


def _texts(result: m.Result) -> tuple[str, ...]:
    return tuple(a.text for a in result.assumptions)


def _series(basis: str) -> str:
    return "total_legal" if basis == "legal" else "total_responsibility"


def balance_projection(as_of: dt.date, horizon: int) -> ProjectionPoint | None:
    """The household total `horizon` days after `as_of` (None if outside the current run)."""
    run = runs.current()
    result = runs.replay(run)
    day = as_of + dt.timedelta(days=horizon)
    row = next(
        (r for r in result.balances if r.series == "total_responsibility" and r.day == day), None
    )
    if row is None:
        return None
    return ProjectionPoint(day, row.expected, row.low, row.high, _texts(result), str(run.id))


def flags(viewer_visible: set[str] | None = None) -> list[FlagInfo]:
    run = runs.current()
    result = runs.replay(run)
    texts = _texts(result)
    return [
        FlagInfo(f.account_id, f.kind, f.first_breach_date, f.shortfall, texts)
        for f in result.flags
        if viewer_visible is None or f.account_id in viewer_visible
    ]


def six_month_position(basis: str = "responsibility") -> PositionInfo:
    run = runs.current()
    result = runs.replay(run)
    assert result.position is not None
    p = result.position
    liquid = next(
        (r.expected for r in result.balances if r.series == _series(basis) and r.day == p.horizon),
        p.liquid_money,
    )
    return PositionInfo(
        p.horizon, p.net_worth, p.net_worth_low, p.net_worth_high, liquid,
        p.loan_outstanding, _texts(result), str(run.id),
    )  # fmt: skip


def year_end_savings(basis: str = "responsibility") -> YearEndInfo:
    run = runs.current()
    result = runs.replay(run)
    assert result.year_end is not None
    y = result.year_end
    return YearEndInfo(
        y.fy_end, y.actual, y.projected, y.projected_low, y.projected_high, y.total,
        _texts(result), str(run.id),
    )  # fmt: skip
