"""T026/T066: recording transactions posts balanced entries, FIFO gains and charges."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.investments.application import transactions as txns
from pfm.investments.application.errors import (
    AlreadyReversed,
    InvalidTransaction,
    SaleExceedsHolding,
)
from pfm.investments.infrastructure.models import InvestmentTransaction, LotAllocation
from pfm.ledger.application import investments_port as ledger
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def lines(entry_id: Any) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    for line in JournalLine.objects.filter(entry_id=entry_id).select_related("ledger_account"):
        sign = 1 if line.side == "D" else -1
        key = line.ledger_account.code
        out[key] = out.get(key, Decimal(0)) + sign * line.amount
    return out


def test_purchase_posts_cost_against_transit(make_holding: Any, buy: Any) -> None:
    holding = make_holding()
    row = buy(
        holding, D(2026, 1, 10), "100", "10", charges=[txns.ChargeInput("stamp_duty", dec("5"))]
    )
    assert row.net_amount == dec("1005.0000") and row.cash_leg_status == "pending_match"
    posted = lines(row.journal_entry_id)
    assert posted["SYS-INVEST-TRANSIT"] == dec("-1005.0000")
    assert posted[f"FA-{holding.id.hex[:12].upper()}"] == dec("1005.0000")


def test_sale_realises_fifo_gain_and_persists_allocations(
    make_holding: Any, buy: Any, sell: Any
) -> None:
    holding = make_holding()
    buy(holding, D(2025, 1, 1), "10", "100")
    buy(holding, D(2025, 6, 1), "10", "200")
    sale = sell(
        holding, D(2026, 1, 1), "15", "300", charges=[txns.ChargeInput("brokerage", dec("50"))]
    )
    assert sale.net_amount == dec("4450.0000")
    posted = lines(sale.journal_entry_id)
    # cost: 10 x 100 + 5 x 200 = 2,000; proceeds 4,450; gain 2,450
    assert posted["SYS-REALISED-GAIN"] == dec("-2450.0000")
    assert posted["SYS-INVEST-TRANSIT"] == dec("4450.0000")
    allocations = LotAllocation.objects.filter(sale_transaction=sale).order_by("acquisition_date")
    assert [a.realised_gain for a in allocations] == [dec("1966.6667"), dec("483.3333")]
    assert sum(a.realised_gain for a in allocations) == dec("2450.0000")


def test_sale_larger_than_holding_is_refused(make_holding: Any, buy: Any, sell: Any) -> None:
    holding = make_holding()
    buy(holding, D(2025, 1, 1), "10", "100")
    with pytest.raises(SaleExceedsHolding):
        sell(holding, D(2025, 2, 1), "10.5", "100")
    assert InvestmentTransaction.objects.filter(holding=holding).count() == 1


def test_loss_posts_to_realised_gain_debit(make_holding: Any, buy: Any, sell: Any) -> None:
    holding = make_holding()
    buy(holding, D(2025, 1, 1), "10", "100")
    sale = sell(holding, D(2025, 2, 1), "10", "60")
    assert lines(sale.journal_entry_id)["SYS-REALISED-GAIN"] == dec("400.0000")


def test_dividend_with_tds_posts_income_and_tax_paid(
    make_holding: Any, actor: Any, audit: Any
) -> None:
    holding = make_holding()
    row = txns.record(
        actor,
        audit,
        holding,
        txns.TxnInput(
            "dividend_payout",
            D(2026, 3, 1),
            gross_amount=dec("1000"),
            charges=[txns.ChargeInput("tds", dec("100"))],
        ),
    )
    assert row.net_amount == dec("900.0000")
    posted = lines(row.journal_entry_id)
    assert posted["SYS-INVEST-TRANSIT"] == dec("900.0000")
    assert posted["SYS-TDS"] == dec("100.0000")
    assert posted["SYS-HOUSEHOLD-INCOME"] == dec("-1000.0000")


def test_natural_key_makes_recording_idempotent(make_holding: Any, actor: Any, audit: Any) -> None:
    holding = make_holding()
    inp = txns.TxnInput(
        "purchase", D(2026, 1, 1), quantity=dec("1"), price=dec("10"), natural_key="abc"
    )
    first = txns.record(actor, audit, holding, inp)
    second = txns.record(actor, audit, holding, inp)
    assert first.id == second.id
    assert InvestmentTransaction.objects.filter(holding=holding).count() == 1


def test_opening_treatment_posts_against_equity(make_holding: Any, buy: Any) -> None:
    holding = make_holding(ledger_treatment="opening_balance")
    row = buy(holding, D(2019, 1, 1), "5", "10")
    posted = lines(row.journal_entry_id)
    assert (
        posted["SYS-OPENING-EQUITY"] == dec("-50.0000") and row.cash_leg_status == "not_applicable"
    )


def test_split_posts_nothing_and_keeps_cost(
    make_holding: Any, buy: Any, actor: Any, audit: Any
) -> None:
    holding = make_holding()
    buy(holding, D(2025, 1, 1), "10", "100")
    split = txns.record(
        actor, audit, holding, txns.TxnInput("split", D(2025, 6, 1), ratio_num=2, ratio_den=1)
    )
    assert split.journal_entry_id is None
    position = txns.holding_position(holding)
    assert position.quantity == dec(20) and position.cost == dec("1000.0000")
    assert position.lots[0].acquired_on == D(2025, 1, 1)


def test_reversal_reverses_ledger_and_frees_units(
    make_holding: Any, buy: Any, sell: Any, actor: Any, audit: Any
) -> None:
    holding = make_holding()
    buy(holding, D(2025, 1, 1), "10", "100")
    sale = sell(holding, D(2025, 2, 1), "10", "150")
    rev = txns.reverse(actor, audit, holding, sale, "entered twice")
    assert rev.reverses_id == sale.id and rev.journal_entry_id is not None
    assert txns.holding_position(holding).quantity == dec(10)
    assert LotAllocation.objects.filter(
        sale_transaction=sale, superseded_by_batch__isnull=False
    ).exists()
    assert JournalEntry.objects.filter(reverses_entry_id=sale.journal_entry_id).exists()
    with pytest.raises(AlreadyReversed):
        txns.reverse(actor, audit, holding, sale, "again")


def test_reversing_a_purchase_that_a_sale_relies_on_is_refused(
    make_holding: Any, buy: Any, sell: Any, actor: Any, audit: Any
) -> None:
    holding = make_holding()
    first = buy(holding, D(2025, 1, 1), "10", "100")
    sell(holding, D(2025, 2, 1), "10", "150")
    with pytest.raises(InvalidTransaction):
        txns.reverse(actor, audit, holding, first, "mistake")


def test_switch_posts_one_entry_without_cash(
    make_holding: Any, make_instrument: Any, buy: Any, actor: Any, audit: Any, people: Any
) -> None:
    old = make_holding()
    new = make_holding(display_name="Other fund", instrument_id=make_instrument().id)
    buy(old, D(2025, 1, 1), "10", "100")
    out_row, in_row = txns.record_switch(
        actor, audit, old, new, D(2026, 1, 1), dec("10"), dec("1500"), dec("30")
    )
    assert out_row.journal_entry_id == in_row.journal_entry_id
    posted = lines(out_row.journal_entry_id)
    assert posted["SYS-REALISED-GAIN"] == dec("-500.0000") and "SYS-INVEST-TRANSIT" not in posted
    assert txns.holding_position(new).cost == dec("1500.0000")


def test_transfer_between_holdings_keeps_lot_dates(
    make_holding: Any, make_instrument: Any, buy: Any, actor: Any, audit: Any
) -> None:
    wallet = make_holding(
        kind="crypto",
        instrument_id=make_instrument(
            kind="crypto_asset", identifier_type="crypto_symbol", identifier="BTC"
        ).id,
    )
    exchange = make_holding(
        kind="crypto", display_name="Exchange", instrument_id=wallet.instrument_id
    )
    buy(wallet, D(2024, 1, 1), "1", "100")
    buy(wallet, D(2025, 1, 1), "1", "200")
    txns.record_transfer(actor, audit, wallet, exchange, D(2026, 1, 1), dec("1.5"))
    assert txns.holding_position(wallet).quantity == dec("0.5")
    moved = txns.holding_position(exchange)
    assert [lot.acquired_on for lot in moved.lots] == [D(2024, 1, 1), D(2025, 1, 1)]
    assert moved.cost == dec("200.0000")  # 100 + half of 200
    assert not LotAllocation.objects.filter(sale_transaction__holding=wallet).exists()


def test_invalid_inputs_are_refused(make_holding: Any, actor: Any, audit: Any) -> None:
    holding = make_holding()
    bad = [
        txns.TxnInput("purchase", D(2026, 1, 1), quantity=None, gross_amount=dec(5)),
        txns.TxnInput("dividend_payout", D(2026, 1, 1), quantity=dec(1), gross_amount=dec(5)),
        txns.TxnInput(
            "purchase",
            D(2026, 1, 1),
            quantity=dec(1),
            price=dec(5),
            charges=[txns.ChargeInput("tds", dec(1))],
        ),
        txns.TxnInput(
            "dividend_payout",
            D(2026, 1, 1),
            gross_amount=dec(5),
            charges=[txns.ChargeInput("brokerage", dec(1))],
        ),
        txns.TxnInput("purchase", D(2026, 1, 1), quantity=dec(1)),
    ]
    for inp in bad:
        with pytest.raises(InvalidTransaction):
            txns.record(actor, audit, holding, inp)


def test_ledger_entries_balance_and_use_template(make_holding: Any, buy: Any) -> None:
    holding = make_holding()
    row = buy(holding, D(2026, 1, 10), "3", "7.5")
    assert ledger.entry_amount(row.journal_entry_id).amount == dec("22.5000")
