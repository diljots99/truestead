"""Turn domain objects into the contract's JSON (decimal strings, ISO dates, no floats)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.common.networth_contract import Due, ValuedItem
from pfm.networth.application.context import money, money_required
from pfm.networth.domain import balance_sheet as bs
from pfm.networth.domain.cash_flow import PeriodCashFlow
from pfm.networth.domain.change_explanation import ChangeExplanation
from pfm.networth.domain.freshness import Freshness
from pfm.networth.domain.liquidity import LiquidityPosition, TierTotal
from pfm.networth.domain.status_split import StatusSplit
from pfm.networth.domain.unknowns import UnknownItem


def iso(day: dt.date | None) -> str | None:
    return day.isoformat() if day else None


def rate(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.4f}"


def status_split_json(split: StatusSplit) -> dict[str, Any]:
    return {
        "verified": money_required(split.verified),
        "derived": money_required(split.derived),
        "inferred": money_required(split.inferred),
        "estimated": money_required(split.estimated),
        "unknown_count": split.unknown_count,
    }


def line_json(line: bs.Line) -> dict[str, Any]:
    return {
        "key": line.key,
        "side": line.side.value,
        "label": line.label,
        "amount": money_required(line.amount),
        "cost": money(line.cost),
        "item_count": line.item_count,
        "unknown_count": line.unknown_count,
        "status_split": status_split_json(line.status_split),
        "oldest_valuation_date": iso(line.oldest_valuation),
        "newest_valuation_date": iso(line.newest_valuation),
        "children": [line_json(c) for c in line.children],
    }


def unknown_json(u: UnknownItem) -> dict[str, Any]:
    return {
        "item_id": u.item_id,
        "source": u.source,
        "label": u.label,
        "side": u.side,
        "reason": {
            "code": u.reason_code,
            "message": u.reason_message,
            "fix_link": u.fix_link or None,
        },
    }


def balance_sheet_json(
    sheet: bs.BalanceSheet, unknowns: list[UnknownItem], unavailable: list[str]
) -> dict[str, Any]:
    return {
        "assets_total": money_required(sheet.assets_total),
        "liabilities_total": money_required(sheet.liabilities_total),
        "net_worth": money_required(sheet.net_worth),
        "excludes_assets": sheet.excludes_assets,
        "excludes_liabilities": sheet.excludes_liabilities,
        "complete": sheet.complete,
        "nothing_recorded": not sheet.lines,
        "asset_lines": [line_json(ln) for ln in sheet.lines if ln.side.value == "asset"],
        "liability_lines": [line_json(ln) for ln in sheet.lines if ln.side.value == "liability"],
        "assets_status_split": status_split_json(sheet.status_split_assets),
        "liabilities_status_split": status_split_json(sheet.status_split_liabilities),
        "unknown_items": [unknown_json(u) for u in unknowns],
        "unavailable_sources": unavailable,
    }


def item_json(item: ValuedItem, basis: str, person: Any) -> dict[str, Any]:
    return {
        "item_id": str(item.item_id),
        "source": {"module": item.source.module, "kind": item.source.kind, "id": item.source.id},
        "side": item.side.value,
        "kind": item.kind.value,
        "label": item.label,
        "value": money(item.value_inr),
        "unknown_reason": None
        if item.unknown_reason is None
        else {"code": item.unknown_reason.value, "message": "", "fix_link": item.fix_link or None},
        "native_value": None
        if item.native_value is None
        else {"amount": str(item.native_value), "currency": item.native_currency},
        "fx_rate": None if item.fx_rate is None else str(item.fx_rate),
        "fx_rate_date": iso(item.fx_rate_date),
        "cost": money(item.cost_inr),
        "fact_status": item.fact_status.value,
        "estimated": item.estimated,
        "valuation_date": iso(item.valuation_date),
        "valuation_source": item.valuation_source or None,
        "your_share": money(item.amount_for(basis, person)),
        "held_in_other_name": item.held_in_other_name,
        "pledged": item.pledged,
        "last_reconciled_through": iso(item.last_reconciled_through),
    }


def freshness_json(f: Freshness, uncategorised_count: int) -> dict[str, Any]:
    return {
        "as_of": f.as_of.isoformat(),
        "complete_to": iso(f.complete_to),
        "stale_after_days": f.stale_after_days,
        "stale_accounts": [
            {
                "account_id": s.item_id,
                "label": s.label,
                "last_reconciled_through": iso(s.last_reconciled_through),
                "reason": s.reason,
                "coverage_link": s.coverage_link,
            }
            for s in f.stale_accounts
        ],
        "uncategorised_count": uncategorised_count,
        "triage_link": "/categorisation" if uncategorised_count else None,
    }


def due_json(d: Due) -> dict[str, Any]:
    return {
        "id": d.id,
        "label": d.label,
        "due_date": d.due_date.isoformat(),
        "amount": money(d.amount),
        "billed_card": d.billed_card,
        "link": d.link or None,
    }


def tier_json(t: TierTotal) -> dict[str, Any]:
    return {
        "amount": money_required(t.amount),
        "item_count": t.item_count,
        "unknown_count": t.unknown_count,
    }


def liquidity_json(p: LiquidityPosition, as_of: dt.date) -> dict[str, Any]:
    return {
        "as_of": as_of.isoformat(),
        "immediately_available": money_required(p.immediately_available.amount),
        "accessible_with_notice": money_required(p.accessible_with_notice.amount),
        "locked": money_required(p.locked.amount),
        "tiers": {
            "immediately_available": tier_json(p.immediately_available),
            "accessible_with_notice": tier_json(p.accessible_with_notice),
            "locked": tier_json(p.locked),
        },
        "dues_window_days": 30,
        "dues_total": money_required(p.dues_total),
        "dues": [due_json(d) for d in p.dues],
        "dues_unknown": [due_json(d) for d in p.dues_unknown],
        "available_after_dues": money_required(p.available_after_dues),
        "unbilled_card_note": money(p.unbilled_card_note),
    }


CONTRIBUTION_NOTICE = (
    "{months}: no salary slip or EPF/NPS statement yet, so contributions aren't counted."
)


def cash_flow_json(f: PeriodCashFlow, triage: bool) -> dict[str, Any]:
    use = f.where_it_went
    return {
        "month": f.month,
        "month_to_date": f.month_to_date,
        "income_take_home": money_required(f.income_take_home),
        "contributions": [
            {
                "kind": c.kind,
                "amount": money(c.amount),
                "counted": c.counted,
                "status": "Unknown" if c.amount is None else "Derived",
                "source_ref": c.source_ref or None,
            }
            for c in f.contributions
        ],
        "income": money_required(f.income),
        "expenses": money_required(f.expenses),
        "net_savings": money_required(f.net_savings),
        "savings_rate": rate(f.savings_rate),
        "savings_rate_take_home_only": rate(f.savings_rate_take_home_only),
        "where_it_went": None
        if use is None
        else {
            "net_invested": money(use.net_invested),
            "loan_principal_repaid": money(use.loan_principal_repaid),
            "change_in_cash": money(use.change_in_cash),
            "difference": money_required(use.difference),
            "difference_causes": [
                {"cause": name, "amount": money_required(amount)}
                for name, amount in use.difference_causes
            ]
            + [{"cause": "not_explained", "amount": money_required(use.not_explained)}],
        },
        "includes_uncategorised": money_required(f.includes_uncategorised),
        "triage_link": "/categorisation" if triage else None,
        "unknown_contribution_months": f.unknown_contribution_months,
        "unknown_contribution_notice": CONTRIBUTION_NOTICE.format(
            months=", ".join(f.unknown_contribution_months)
        )
        if f.unknown_contribution_months
        else None,
    }


def explanation_json(e: ChangeExplanation) -> dict[str, Any]:
    return {
        "period_start": e.period_start.isoformat(),
        "period_end": e.period_end.isoformat(),
        "opening_net_worth": money_required(e.opening_net_worth),
        "closing_net_worth": money_required(e.closing_net_worth),
        "change": money_required(e.change),
        "net_savings": money_required(e.net_savings),
        "investment_value_change": money_required(e.investment_value_change),
        "other_changes": [{"cause": c, "amount": money_required(a)} for c, a in e.other_changes],
        "investment_flows_known": e.investment_flows_known,
        "check": money_required(e.check),
    }
