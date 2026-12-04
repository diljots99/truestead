"""Every entry the investment posting templates make balances (T011): debits equal credits for a
purchase, a sale with gain, a dividend, a capital repayment and a switch."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.investments.application import transactions as txns
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_every_posted_entry_balances(actor, audit, make_holding, buy, sell):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 2, 1), "4", "150")
    for kind, amount in (("dividend_payout", "100"), ("distribution_capital_repayment", "50")):
        txns.record(
            actor, audit, holding, txns.TxnInput(kind, D(2024, 3, 1), gross_amount=dec(amount))
        )
    other = make_holding(display_name="Switch target")
    txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput("switch_out", D(2024, 4, 1), quantity=dec("2"), price=dec("120")),
    )
    txns.record(
        actor,
        audit,
        other,
        txns.TxnInput("switch_in", D(2024, 4, 1), quantity=dec("2"), price=dec("120")),
    )
    entries = list(JournalEntry.objects.all())
    assert entries
    for entry in entries:
        lines = JournalLine.objects.filter(entry=entry)
        debit = sum((ln.amount for ln in lines if ln.side == "D"), dec(0))
        credit = sum((ln.amount for ln in lines if ln.side == "C"), dec(0))
        assert debit == credit, entry.id
