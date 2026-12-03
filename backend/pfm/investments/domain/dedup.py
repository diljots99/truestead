"""Natural keys and overlap de-duplication across statements (research R11)."""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal


def natural_key(
    holding_ref: str,
    trade_date: dt.date,
    type_: str,
    quantity: Decimal | None,
    amount: Decimal | None,
    reference: str = "",
) -> str:
    """A stable key for one statement line: the same line in two overlapping files gets the same
    key. Quantities and amounts are normalised so 10.000 and 10 match."""
    parts = [
        holding_ref.strip().upper(),
        trade_date.isoformat(),
        type_,
        "" if quantity is None else f"{quantity.normalize():f}",
        "" if amount is None else f"{amount.normalize():f}",
        reference.strip().upper(),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:40]


@dataclass(frozen=True)
class Incoming:
    key: str
    holding_ref: str
    trade_date: dt.date
    type: str
    quantity: Decimal | None


@dataclass(frozen=True)
class Partition:
    new: tuple[Incoming, ...]
    already_recorded: tuple[Incoming, ...]
    needs_review: tuple[Incoming, ...]  # near matches: same day, type and units, another amount


def partition(
    incoming: Iterable[Incoming], existing_keys: set[str], existing_loose: set[tuple[object, ...]]
) -> Partition:
    """Split a statement's lines into new, already recorded and near matches for the owner."""
    new: list[Incoming] = []
    seen: list[Incoming] = []
    review: list[Incoming] = []
    for line in incoming:
        loose = (line.holding_ref.strip().upper(), line.trade_date, line.type, line.quantity)
        if line.key in existing_keys:
            seen.append(line)
        elif loose in existing_loose:
            review.append(line)
        else:
            new.append(line)
    return Partition(tuple(new), tuple(seen), tuple(review))
