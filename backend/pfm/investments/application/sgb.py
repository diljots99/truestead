"""Sovereign gold bonds: terms, expected half-yearly interest and matching an arriving credit
(FR-022). Interest is a fixed share of the issue price per unit; redemption is a sale."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import Actor
from pfm.investments.application import transactions as txns
from pfm.investments.application.errors import InvalidTransaction
from pfm.investments.domain.lots import money4
from pfm.investments.domain.replay import replay
from pfm.investments.infrastructure.models import Holding, Instrument, InvestmentTransaction


@dataclass(frozen=True)
class ExpectedInterest:
    due_on: dt.date
    amount: Decimal


def _add_months(day: dt.date, months: int) -> dt.date:
    total = day.year * 12 + day.month - 1 + months
    year, month = divmod(total, 12)
    last = (dt.date(year + (month == 11), month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month + 1, min(day.day, last))


def terms_of(holding: Holding) -> Instrument:
    instrument = Instrument.objects.filter(id=holding.instrument_id, kind="sgb_series").first()  # type: ignore[misc]
    if instrument is None or not (
        instrument.issue_date and instrument.issue_price and instrument.interest_rate_pct
    ):
        raise InvalidTransaction("This bond has no issue date, issue price and rate recorded.")
    return instrument


def expected(holding: Holding, upto: dt.date) -> list[ExpectedInterest]:
    """Half-yearly interest on the units held on each due date, up to `upto` or maturity."""
    instrument = terms_of(holding)
    result: list[ExpectedInterest] = []
    index = 1
    while True:
        due = _add_months(instrument.issue_date, 6 * index)  # type: ignore[arg-type]
        if due > upto or (instrument.maturity_date and due > instrument.maturity_date):
            return result
        held = sum(
            (
                lot.units
                for lot in replay(
                    [
                        txns.to_txn(r)
                        for r in InvestmentTransaction.objects.filter(
                            holding=holding, trade_date__lte=due
                        )
                    ]
                ).lots
            ),
            Decimal(0),
        )
        amount = money4(held * instrument.issue_price * instrument.interest_rate_pct / 100 / 2)
        if amount > 0:
            result.append(ExpectedInterest(due, amount))
        index += 1


def match_credit(
    actor: Actor, audit: AuditActor, holding: Holding, on: dt.date, amount: Decimal, window: int = 7
) -> InvestmentTransaction | None:
    """Record an arriving credit as SGB interest when it equals an expected one within a week."""
    for item in expected(holding, on + dt.timedelta(days=window)):
        if item.amount == amount and abs((item.due_on - on).days) <= window:
            return txns.record(
                actor,
                audit,
                holding,
                txns.TxnInput(
                    "coupon", on, gross_amount=amount, natural_key=f"sgb-interest:{item.due_on}"
                ),
            )
    return None
