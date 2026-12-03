"""Retirement accounts: EPF, PPF and NPS balances, contributions and dates (FR-024).

The balance is the last confirmed one with its as-of date; unconfirmed interest is never added to
it. A projection, when shown, is labelled and kept apart.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.investments.application import holdings, portfolio
from pfm.investments.application.errors import InvalidHolding
from pfm.investments.domain import retirement as rules
from pfm.investments.infrastructure.models import (
    Holding,
    InvestmentTransaction,
    RetirementAccount,
    StatedValue,
)

SCHEMES = ("epf", "ppf", "nps")


def create_account(
    audit: AuditActor,
    holding: Holding,
    *,
    scheme: str,
    opened_on: dt.date | None = None,
    maturity_or_vesting_date: dt.date | None = None,
    establishment_name: str | None = None,
    nps_retirement_age: int | None = None,
) -> RetirementAccount:
    if scheme not in SCHEMES or holding.kind != scheme:
        raise InvalidHolding("The scheme must match the kind of holding.")
    maturity = maturity_or_vesting_date
    if scheme == "ppf" and opened_on and maturity is None:
        maturity = rules.ppf_maturity(opened_on)
    row = RetirementAccount.objects.create(
        holding=holding,
        scheme=scheme,
        opened_on=opened_on,
        maturity_or_vesting_date=maturity,
        establishment_name=establishment_name,
        nps_retirement_age=nps_retirement_age or (60 if scheme == "nps" else None),
        created_by=audit.actor_id,
    )
    record_audit(audit, "create", "investment_retirement", row.id, after={"scheme": scheme})
    return row  # type: ignore[no-any-return]


def confirm_balance(
    audit: AuditActor,
    account: RetirementAccount,
    as_of: dt.date,
    amount: Decimal,
    document_id: Any = None,
) -> None:
    from pfm.investments.application import stated_values

    stated_values.record(
        audit, account.holding, as_of, amount, "statement", document_id=document_id
    )
    if account.last_statement_date is None or account.last_statement_date < as_of:
        account.last_statement_date = as_of
        account.save(update_fields=["last_statement_date"])


def summary(actor: Actor, as_of: dt.date) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    total = Decimal(0)
    for account in RetirementAccount.objects.select_related("holding"):
        holding = account.holding
        if holding not in holdings.visible_holdings(actor):
            continue
        view = portfolio.view_of(holding, as_of)
        rows = [
            (r.type, r.trade_date, r.net_amount or r.gross_amount or Decimal(0))
            for r in InvestmentTransaction.objects.filter(holding=holding)
        ]
        stated = (
            StatedValue.objects.filter(holding=holding, as_of__lte=as_of).order_by("-as_of").first()
        )
        s = rules.summarise(
            view.valuation.amount,
            stated.as_of if stated else None,
            rows,
            as_of,
            account.maturity_or_vesting_date,
        )
        if s.balance is not None:
            total += s.balance
        items.append(
            {
                "holding_id": str(holding.id),
                "scheme": account.scheme,
                "tier": holding.tier,
                "display_name": holding.display_name,
                "balance": None if s.balance is None else f"{s.balance:f}",
                "balance_status": view.valuation.status,
                "as_of": s.as_of.isoformat() if s.as_of else None,
                "contributions_this_fy": f"{s.contributions_fy:f}",
                "employee_this_fy": f"{s.employee_fy:f}",
                "employer_this_fy": f"{s.employer_fy:f}",
                "interest_this_fy": f"{s.interest_fy:f}",
                "maturity_or_vesting_date": s.maturity_date.isoformat()
                if s.maturity_date
                else None,
                "projection": None,
                "projection_label": "A projection is never added to the balance.",
            }
        )
    return {"as_of": as_of.isoformat(), "accounts": items, "total": f"{total:f}", "currency": "INR"}
