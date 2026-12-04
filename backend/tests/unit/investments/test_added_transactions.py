"""Bond coupon and maturity, trust distributions, crypto transfers between own holdings and the
P2P types, as the replay sees them (T124). Income rows never touch units; a transfer keeps the
lot's original date; capital repaid lowers cost, not units."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.investments.domain.replay import Txn, replay

D = dt.date
dec = Decimal


def txn(type_: str, day: dt.date, qty: str | None = None, net: str | None = None, **kw) -> Txn:
    return Txn(
        id=kw.pop("id", uuid.uuid4()),
        type=type_,
        trade_date=day,
        quantity=dec(qty) if qty else None,
        net_amount=dec(net) if net else None,
        **kw,
    )


def test_a_bond_coupon_leaves_units_and_cost_alone_and_maturity_closes_it():
    held = [
        txn("purchase", D(2023, 1, 1), "10", "10000"),
        txn("coupon", D(2023, 7, 1), None, "400"),
    ]
    position = replay(held)
    assert (position.quantity, position.cost) == (dec("10"), dec("10000.0000"))
    closed = replay([*held, txn("maturity", D(2024, 1, 1), "10", "10400")])
    assert closed.quantity == 0 and closed.cost == 0


def test_trust_distributions_split_and_only_the_repayment_lowers_cost():
    position = replay(
        [
            txn("purchase", D(2024, 1, 1), "100", "10000"),
            txn("distribution_interest", D(2024, 3, 1), None, "50"),
            txn("distribution_dividend", D(2024, 3, 1), None, "30"),
            txn("distribution_capital_repayment", D(2024, 3, 1), None, "20"),
        ]
    )
    assert position.quantity == dec("100")
    assert position.cost == dec("9980.0000")


def test_a_crypto_transfer_between_own_holdings_keeps_the_lot_date_and_is_no_sale():
    source = replay(
        [
            txn("purchase", D(2023, 2, 1), "2", "4000"),
            txn("crypto_transfer_out", D(2024, 5, 1), "2", "4000"),
        ]
    )
    assert source.quantity == 0
    destination = replay(
        [txn("crypto_transfer_in", D(2024, 5, 1), "2", "4000", origin_date=D(2023, 2, 1))]
    )
    (lot,) = destination.lots
    assert lot.acquired_on == D(2023, 2, 1) and lot.cost == dec("4000.0000")


def test_p2p_flows_do_not_change_units():
    position = replay(
        [
            txn("purchase", D(2024, 1, 1), "1", "5000"),
            txn("p2p_repayment", D(2024, 2, 1), None, "500"),
            txn("p2p_default", D(2024, 3, 1), None, "100"),
            txn("p2p_write_off", D(2024, 4, 1), None, "100"),
        ]
    )
    assert position.quantity == dec("1")
