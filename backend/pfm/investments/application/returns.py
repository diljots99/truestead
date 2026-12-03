"""Returns service: XIRR, CAGR and absolute, per holding, class or portfolio (FR-019..FR-021,
FR-013b). Unknown, with the reason, when any input is unknown. Computed on read, never stored."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.investments.application import errors, portfolio, ports
from pfm.investments.application import holdings as holdings_service
from pfm.investments.domain import cashflows, returns
from pfm.investments.domain.cashflows import CashFlow
from pfm.investments.domain.lots import money4
from pfm.investments.infrastructure.models import Holding, InvestmentTransaction

INTERNAL_INTEREST_KINDS = {"epf", "ppf", "nps"}
LABEL = "Computed from recorded facts and published prices."
PERIODS = ("all", "fy", "1y", "3y", "5y", "custom")


class ReturnsError(ValueError):
    pass


@dataclass(frozen=True)
class Window:
    start: dt.date | None
    end: dt.date


def financial_year_start(day: dt.date) -> dt.date:
    return dt.date(day.year if day.month >= 4 else day.year - 1, 4, 1)


def _years_back(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def window_for(period: str, as_of: dt.date, start: dt.date | None, end: dt.date | None) -> Window:
    if period not in PERIODS:
        raise ReturnsError(f"The period is one of {', '.join(PERIODS)}.")
    if period == "all":
        return Window(None, as_of)
    if period == "fy":
        return Window(financial_year_start(as_of) - dt.timedelta(days=1), as_of)
    if period == "custom":
        if start is None or end is None or start >= end:
            raise ReturnsError("A custom period needs a start before its end.")
        return Window(start, end)
    return Window(_years_back(as_of, int(period[0])), as_of)


def holding_flows(holding: Holding, upto: dt.date) -> list[CashFlow]:
    rows = list(InvestmentTransaction.objects.filter(holding=holding, trade_date__lte=upto))
    undone = {r.reverses_id for r in rows if r.type == "reversal"}
    flows: list[CashFlow] = []
    for row in rows:
        if row.type == "reversal" or row.id in undone:
            continue
        amount = row.net_amount if row.net_amount is not None else row.gross_amount
        if amount is None:
            continue
        paid_out = holding.kind not in INTERNAL_INTEREST_KINDS
        flows.extend(cashflows.flows_for(row.type, row.trade_date, amount, paid_out=paid_out))
    return flows


def _to_inr(holding: Holding, flows: Sequence[CashFlow]) -> list[CashFlow] | None:
    if holding.currency == "INR":
        return list(flows)
    out: list[CashFlow] = []
    for flow in flows:
        rate = ports.fx_rates().rate_on(holding.currency, flow.on)
        if rate is None:
            return None
        out.append(CashFlow(flow.on, money4(flow.amount * rate)))
    return out


def _end_value(view: portfolio.HoldingView, basis: str) -> Decimal | None:
    return view.value_inr if basis == "inr" else view.valuation.amount


def _flow_json(flows: Sequence[CashFlow]) -> list[dict[str, str]]:
    return [{"date": f.on.isoformat(), "amount": f"{f.amount:f}"} for f in flows]


def holding_return(
    holding: Holding, window: Window, as_of: dt.date, basis: str
) -> tuple[list[CashFlow] | None, str, bool]:
    """Flows for one holding in the window with the end value added, or (None, reason, False)."""
    end_view = portfolio.view_of(holding, window.end)
    end_value = _end_value(end_view, basis)
    if end_value is None:
        return None, "No value is available at the end date.", False
    flows = holding_flows(holding, window.end)
    if basis == "inr":
        converted = _to_inr(holding, flows)
        if converted is None:
            return None, "An exchange rate is missing, so the rupee return is Unknown.", False
        flows = converted
    if window.start is None:
        return [*flows, CashFlow(window.end, end_value)], "", True
    start_view = portfolio.view_of(holding, window.start)
    start_value = _end_value(start_view, basis)
    built = returns.period_flows(flows, window.start, window.end, start_value, end_value)
    if built is None:
        return None, "No price is available at the start of the period.", False
    return built, "", True


def compute(
    holdings: Sequence[Holding],
    period: str,
    as_of: dt.date,
    *,
    start: dt.date | None = None,
    end: dt.date | None = None,
    basis: str = "inr",
) -> dict[str, Any]:
    if basis not in ("inr", "native"):
        raise ReturnsError("The basis is inr or native.")
    if basis == "native" and len({h.currency for h in holdings}) > 1:
        raise ReturnsError("A native-currency return needs holdings in one currency.")
    window = window_for(period, as_of, start, end)
    pooled: list[CashFlow] = []
    excluded: list[dict[str, str]] = []
    for holding in holdings:
        flows, reason, ok = holding_return(holding, window, as_of, basis)
        if not ok or flows is None:
            excluded.append({"id": str(holding.id), "name": holding.display_name, "reason": reason})
            continue
        pooled.extend(flows)
    result = returns.xirr(pooled) if pooled else returns.RateResult(None, "Nothing to measure.")
    outflows = -sum((f.amount for f in pooled if f.amount < 0), Decimal(0))
    inflows = sum((f.amount for f in pooled if f.amount > 0), Decimal(0))
    last_value = next(
        (f.amount for f in reversed(pooled) if f.on == window.end and f.amount > 0), None
    )
    absolute = (
        returns.absolute_return(last_value, inflows - last_value, outflows)
        if last_value is not None
        else returns.RateResult(None, "No end value.")
    )
    only_inflow_flows = [f for f in pooled if f.amount < 0]
    growth = (
        returns.cagr(-only_inflow_flows[0].amount, last_value, only_inflow_flows[0].on, window.end)
        if len(only_inflow_flows) == 1 and last_value is not None
        else returns.RateResult(None, "Growth rate applies to a single investment.")
    )
    return {
        "period": period,
        "start": window.start.isoformat() if window.start else None,
        "end": window.end.isoformat(),
        "basis": basis,
        "xirr": _pct(result),
        "xirr_reason": result.reason,
        "cagr": _pct(growth),
        "absolute": _pct(absolute),
        "cash_flows": _flow_json(sorted(pooled, key=lambda f: f.on)),
        "excluded": excluded,
        "label": LABEL,
    }


def _pct(result: returns.RateResult) -> str | None:
    return None if result.rate is None else f"{(result.rate * 100).quantize(Decimal('0.01')):f}"


def for_scope(
    actor: Any,
    scope: str,
    scope_id: str | None,
    period: str,
    as_of: dt.date,
    **kw: Any,
) -> dict[str, Any]:
    visible = holdings_service.visible_holdings(actor)
    if scope == "holding":
        chosen = [h for h in visible if str(h.id) == scope_id]
        if not chosen:
            raise errors.UnknownHolding("No such holding.")
    elif scope == "class":
        chosen = [h for h in visible if portfolio.view_of(h, as_of).asset_class == scope_id]
    elif scope == "portfolio":
        chosen = visible
    else:
        raise ReturnsError("The scope is holding, class or portfolio.")
    return compute(chosen, period, as_of, **kw)


def uuid_or_none(value: str | None) -> uuid.UUID | None:
    return uuid.UUID(value) if value else None
