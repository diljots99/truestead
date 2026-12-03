"""Replay a holding's transactions into lots, allocations and a position (research R4, R5).

Pure and deterministic: the same transactions in any input order give the same result, because
replay sorts by (trade date, sequence, id). FIFO consumes the oldest lot first. A split or bonus
changes units, not total cost; a bonus lot has zero cost and its own date. A reversal cancels the
transaction it names. Quantities stay `Decimal` at full precision; cost and proceeds are rounded
to four decimals only where a lot is partly consumed.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from pfm.investments.domain.lots import (
    ZERO,
    Lot,
    LotAllocationPreview,
    Position,
    money4,
)

ADD_TYPES = frozenset(
    {
        "purchase",
        "sip_instalment",
        "switch_in",
        "dividend_reinvest",
        "rights",
        "crypto_transfer_in",
    }
)
REMOVE_TYPES = frozenset(
    {"redemption", "sale", "switch_out", "crypto_transfer_out", "maturity", "call"}
)
RATIO_TYPES = frozenset({"split", "merger"})


class ReplayError(ValueError):
    """The transactions cannot be replayed (a sale larger than the open quantity, a bad ratio)."""

    code = "invalid_transactions"


class NegativeUnits(ReplayError):
    code = "units_would_go_negative"


@dataclass(frozen=True)
class Txn:
    id: uuid.UUID
    type: str
    trade_date: dt.date
    sequence: int = 0
    quantity: Decimal | None = None
    net_amount: Decimal | None = None  # cost for additions, net proceeds for removals
    ratio_num: int | None = None
    ratio_den: int | None = None
    reverses_id: uuid.UUID | None = None
    origin_date: dt.date | None = None  # a transfer-in keeps the lots' original purchase date


def _order(txns: Iterable[Txn]) -> list[Txn]:
    return sorted(
        txns,
        key=lambda t: (t.trade_date, t.sequence, t.origin_date or t.trade_date, str(t.id)),
    )


def _live(txns: list[Txn]) -> list[Txn]:
    cancelled = {t.reverses_id for t in txns if t.type == "reversal" and t.reverses_id}
    return [t for t in txns if t.type != "reversal" and t.id not in cancelled]


def _take(position: Position, txn: Txn) -> None:
    need = txn.quantity or ZERO
    if need <= 0:
        raise ReplayError("A sale needs a quantity above zero.")
    if need > position.quantity:
        raise NegativeUnits(
            f"This would sell {need.normalize():f} units but only "
            f"{position.quantity.normalize():f} are held on {txn.trade_date.isoformat()}."
        )
    proceeds = txn.net_amount or ZERO
    left = need
    parts: list[LotAllocationPreview] = []
    remaining_proceeds = proceeds
    for lot in list(position.lots):
        if left == 0:
            break
        taken = min(lot.units, left)
        last = taken == left
        cost = lot.cost if taken == lot.units else money4(lot.cost * taken / lot.units)
        share = remaining_proceeds if last else money4(proceeds * taken / need)
        remaining_proceeds -= share
        parts.append(
            LotAllocationPreview(
                txn.id, lot.origin_id, lot.acquired_on, txn.trade_date, taken, cost, share
            )
        )
        lot.units -= taken
        lot.cost -= cost
        left -= taken
        if lot.units == 0:
            position.lots.remove(lot)
    position.allocations.extend(parts)


def _repay(position: Position, amount: Decimal) -> None:
    """Capital comes back (REIT/InvIT, part redemption): the lots' cost falls pro rata, never below
    zero. Units and dates stay."""
    total = position.cost
    reduction = min(amount, total)
    if reduction <= 0:
        return
    left = reduction
    for index, lot in enumerate(position.lots):
        last = index == len(position.lots) - 1
        part = left if last else min(left, money4(lot.cost * reduction / total))
        part = min(part, lot.cost)
        lot.cost -= part
        left -= part


def replay(transactions: Iterable[Txn]) -> Position:
    position = Position()
    for txn in _live(_order(transactions)):
        if txn.type in ADD_TYPES:
            qty = txn.quantity or ZERO
            if qty <= 0:
                raise ReplayError("A purchase needs a quantity above zero.")
            position.lots.append(
                Lot(txn.id, txn.origin_date or txn.trade_date, qty, qty, txn.net_amount or ZERO)
            )
        elif txn.type == "bonus":
            qty = txn.quantity or ZERO
            if qty <= 0:
                raise ReplayError("A bonus needs a quantity above zero.")
            position.lots.append(Lot(txn.id, txn.trade_date, qty, qty, ZERO, bonus=True))
        elif txn.type in REMOVE_TYPES:
            _take(position, txn)
        elif txn.type == "distribution_capital_repayment":
            _repay(position, txn.net_amount or ZERO)
        elif txn.type in RATIO_TYPES and txn.ratio_num and txn.ratio_den:
            factor = Decimal(txn.ratio_num) / Decimal(txn.ratio_den)
            for lot in position.lots:
                lot.units *= factor
                lot.original_units *= factor
        elif txn.type in RATIO_TYPES and txn.type == "split":
            raise ReplayError("A split needs both parts of its ratio.")
    return position
