"""Read models for tax and reporting: realised gains, income, foreign assets, 80C (T130, T132)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.investments.application import portfolio
from pfm.investments.infrastructure.models import (
    Holding,
    InvestmentTransaction,
    LotAllocation,
    TransactionCharge,
)


def fy_bounds(fy_start_year: int) -> tuple[dt.date, dt.date]:
    return dt.date(fy_start_year, 4, 1), dt.date(fy_start_year + 1, 3, 31)


def realised_gains(fy_start_year: int) -> list[dict[str, Any]]:
    start, end = fy_bounds(fy_start_year)
    rows = LotAllocation.objects.filter(
        sale_transaction__trade_date__gte=start,
        sale_transaction__trade_date__lte=end,
        superseded_by_batch__isnull=True,
    ).select_related("sale_transaction__holding")
    result: list[dict[str, Any]] = []
    for a in rows.order_by("sale_transaction__trade_date", "id"):
        holding = a.sale_transaction.holding
        result.append(
            {
                "holding_id": str(holding.id),
                "holding_name": holding.display_name,
                "asset_class": portfolio.view_of(
                    holding, a.sale_transaction.trade_date
                ).asset_class,
                "sale_date": a.sale_transaction.trade_date.isoformat(),
                "acquisition_date": a.acquisition_date.isoformat(),
                "units": f"{a.units.normalize():f}",
                "cost": f"{a.cost:f}",
                "proceeds": f"{a.proceeds:f}",
                "gain": f"{a.realised_gain:f}",
                "holding_period_days": a.holding_period_days,
                "currency": holding.currency,
                "foreign_asset": holding.foreign_asset,
                "cost_inr": None if a.cost_inr is None else f"{a.cost_inr:f}",
                "proceeds_inr": None if a.proceeds_inr is None else f"{a.proceeds_inr:f}",
            }
        )
    return result


def income_summary(fy_start_year: int) -> list[dict[str, Any]]:
    start, end = fy_bounds(fy_start_year)
    income_types = [
        "dividend_payout",
        "coupon",
        "distribution_interest",
        "distribution_dividend",
        "interest_credit",
    ]
    out: dict[Any, dict[str, Decimal]] = {}
    for row in InvestmentTransaction.objects.filter(
        type__in=income_types, trade_date__gte=start, trade_date__lte=end
    ).select_related("holding"):
        tds = sum(
            (c.amount for c in TransactionCharge.objects.filter(transaction=row, kind="tds")),
            Decimal(0),
        )
        slot = out.setdefault(row.holding, {"gross": Decimal(0), "tds": Decimal(0)})
        slot["gross"] += row.gross_amount or Decimal(0)
        slot["tds"] += tds
    return [
        {
            "holding_id": str(h.id),
            "holding_name": h.display_name,
            "gross": f"{v['gross']:f}",
            "tds": f"{v['tds']:f}",
            "currency": h.currency,
        }
        for h, v in sorted(out.items(), key=lambda kv: kv[0].display_name)
    ]


def foreign_asset_statement(calendar_year: int) -> list[dict[str, Any]]:
    start, end = dt.date(calendar_year, 1, 1), dt.date(calendar_year, 12, 31)
    result: list[dict[str, Any]] = []
    for holding in Holding.objects.filter(foreign_asset=True).order_by("display_name"):
        opening = portfolio.view_of(holding, start - dt.timedelta(days=1))
        closing = portfolio.view_of(holding, end)
        buys = InvestmentTransaction.objects.filter(
            holding=holding,
            type__in=["purchase", "sip_instalment", "rights"],
            trade_date__gte=start,
            trade_date__lte=end,
        )
        sells = InvestmentTransaction.objects.filter(
            holding=holding,
            type__in=["sale", "redemption"],
            trade_date__gte=start,
            trade_date__lte=end,
        )
        bought = sum((b.net_amount or Decimal(0) for b in buys), Decimal(0))
        sold = sum((s.net_amount or Decimal(0) for s in sells), Decimal(0))
        result.append(
            {
                "holding_id": str(holding.id),
                "holding_name": holding.display_name,
                "currency": holding.currency,
                "opening_value": None
                if opening.valuation.amount is None
                else f"{opening.valuation.amount:f}",
                "closing_value": None
                if closing.valuation.amount is None
                else f"{closing.valuation.amount:f}",
                "acquisition_cost": f"{bought:f}",
                "sale_proceeds": f"{sold:f}",
                "peak_value": None,
                "peak_note": "Peak value is Unknown without daily prices.",
            }
        )
    return result


def section_80c_contributions(fy_start_year: int) -> list[dict[str, Any]]:
    start, end = fy_bounds(fy_start_year)
    out: list[dict[str, Any]] = []
    for holding in Holding.objects.filter(kind__in=["ppf", "epf"]).order_by("display_name"):
        total = sum(
            (
                r.net_amount or r.gross_amount or Decimal(0)
                for r in InvestmentTransaction.objects.filter(
                    holding=holding,
                    type__in=["contribution_employee", "purchase"],
                    trade_date__gte=start,
                    trade_date__lte=end,
                )
            ),
            Decimal(0),
        )
        out.append({"holding_id": str(holding.id), "scheme": holding.kind, "amount": f"{total:f}"})
    return out
