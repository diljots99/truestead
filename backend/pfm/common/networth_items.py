"""Building net-worth items the same way in every contributor (F07 research R2).

The side follows from the kind, a missing value always carries a reason and is Unknown (never zero),
and a known value is split across its holders on both bases so the parts add up to the paisa.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from pfm.common.money import Money
from pfm.common.networth_contract import (
    LIABILITY_KINDS,
    FactStatus,
    Kind,
    ShareAmount,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)
from pfm.common.shares import Share, allocate_balance, held_by_others


def inr(value: Decimal) -> Decimal:
    """Rupees to two places, the last step before an item is built."""
    return Money(value, "INR").rounded().amount


def share_amounts(shares: Sequence[Share], value: Decimal) -> tuple[ShareAmount, ...]:
    if not shares:
        return ()
    legal = allocate_balance(Money(value, "INR"), shares, "legal").amounts
    resp = allocate_balance(Money(value, "INR"), shares, "responsibility").amounts
    return tuple(
        ShareAmount(s.person_id, legal[s.person_id].amount, resp[s.person_id].amount)
        for s in shares
    )


def valued_item(
    *,
    module: str,
    record_kind: str,
    record_id: uuid.UUID,
    kind: Kind,
    label: str,
    day: dt.date,
    value: Decimal | None,
    shares: Sequence[Share] = (),
    viewer: uuid.UUID | None = None,
    unknown_reason: UnknownReason | None = None,
    item_id: uuid.UUID | None = None,
    part: str = "",
    **extra: Any,
) -> ValuedItem:
    """`part` tells apart several items made from one record (a card's billed and unbilled)."""
    amount = None if value is None else inr(value)
    if item_id is None:
        item_id = uuid.uuid5(record_id, part) if part else record_id
    extra.setdefault("valuation_date", day)
    if amount is None:
        extra["fact_status"] = FactStatus.UNKNOWN
    return ValuedItem(
        item_id=item_id,
        source=SourceRef(module, record_kind, str(record_id)),
        side=Side.LIABILITY if kind in LIABILITY_KINDS else Side.ASSET,
        kind=kind,
        label=label,
        value_inr=amount,
        unknown_reason=unknown_reason if amount is None else None,
        shares=() if amount is None else share_amounts(shares, amount),
        held_in_other_name=bool(shares) and viewer is not None and held_by_others(shares, viewer),
        **extra,
    )
