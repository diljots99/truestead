"""The read DTOs other modules may import: `investments.application` is the only public door
(contracts/ingestion-port.md section 5). Money is a decimal string plus currency."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.identity.application.membership import Actor
from pfm.investments.application import allocation as allocation_service
from pfm.investments.application import metals as metals_service
from pfm.investments.application import portfolio, reports, retirement, returns, sips
from pfm.investments.application.events import HoldingValuationInputsChanged
from pfm.investments.infrastructure.models import MetalItem, SipPlan

__all__ = [
    "HoldingValuationInputsChanged",
    "allocation",
    "foreign_asset_statement",
    "holder_shares",
    "holding_valuations",
    "income_summary",
    "pledge_items",
    "pledge_status",
    "pledged_items_value",
    "realised_gains",
    "release_pledge",
    "report_holdings",
    "retirement_totals",
    "returns_for",
    "section_80c_contributions",
    "sip_status",
]

realised_gains = reports.realised_gains
income_summary = reports.income_summary
foreign_asset_statement = reports.foreign_asset_statement
section_80c_contributions = reports.section_80c_contributions
pledge_items = metals_service.pledge_items
release_pledge = metals_service.release_pledge
pledge_status = metals_service.pledge_status


def holding_valuations(
    actor: Actor,
    as_of: dt.date,
    view: str = "responsibility",
    knowledge: dt.datetime | None = None,
) -> dict[str, Any]:
    """Holdings valued as of a date; `knowledge` ignores prices published after that moment."""
    summary = portfolio.portfolio_summary(actor, as_of, view=view, knowledge=knowledge)
    return {
        "holdings": summary["holdings"],
        "unvalued": summary["unvalued"],
        "as_of": summary["as_of"],
    }


def retirement_totals(actor: Actor, as_of: dt.date) -> dict[str, Any]:
    return retirement.summary(actor, as_of)


def allocation(actor: Actor, as_of: dt.date, view: str = "responsibility") -> dict[str, Any]:
    return allocation_service.allocation_view(actor, as_of, view)


def returns_for(
    actor: Actor, scope: str, scope_id: str | None, period: str, as_of: dt.date
) -> dict[str, Any]:
    return returns.for_scope(actor, scope, scope_id, period, as_of)


def pledged_items_value(actor: Actor, loan_id: uuid.UUID, as_of: dt.date) -> list[dict[str, Any]]:
    items = []
    for item_id in metals_service.pledge_status(loan_id):
        item = MetalItem.objects.get(id=item_id)
        view = portfolio.view_of(item.holding, as_of)
        items.append(portfolio.holding_json(view, as_of))
    return items


def sip_status(as_of: dt.date) -> list[dict[str, Any]]:
    return [sips.plan_json(p, as_of) for p in SipPlan.objects.exclude(status="ended")]


def report_holdings() -> list[dict[str, Any]]:
    """Active holdings as facts for financial reports (F11): ledger account, kind, name, last4."""
    from pfm.investments.infrastructure.models import Holding

    return [
        {
            "id": h.id,
            "ledger_account_id": h.ledger_account_id,
            "kind": h.kind,
            "name": h.display_name,
            "last4": h.account_ref_last4,
            "currency": h.currency,
        }
        for h in Holding.objects.filter(state="active")
    ]


def holder_shares(ledger_account_id: uuid.UUID, day: dt.date) -> list[tuple[uuid.UUID, Any, Any]]:
    """(person, legal %, responsibility %) holding an investment's ledger account on a date."""
    from pfm.investments.application import shares as share_service
    from pfm.investments.infrastructure.models import Holding

    holding = Holding.objects.filter(ledger_account_id=ledger_account_id).first()
    if holding is None:
        return []
    return [
        (s.person_id, s.legal_pct, s.responsibility_pct)
        for s in share_service.shares_for(holding, day)
    ]
