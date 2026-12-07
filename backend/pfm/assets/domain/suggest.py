"""Which posted purchases look like an asset worth registering (R8): a pure rule."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from decimal import Decimal


def suggestion_reason(
    *,
    amount: Decimal,
    threshold: Decimal,
    category_id: uuid.UUID | None,
    durable_category_ids: Collection[uuid.UUID],
    merchant_hit: bool,
    capitalised: bool,
    dismissed: bool,
) -> str | None:
    """ "category", "merchant", "category_and_merchant", or None when no suggestion applies."""
    if capitalised or dismissed or amount < threshold:
        return None
    by_category = category_id is not None and category_id in set(durable_category_ids)
    if by_category and merchant_hit:
        return "category_and_merchant"
    if by_category:
        return "category"
    if merchant_hit:
        return "merchant"
    return None
