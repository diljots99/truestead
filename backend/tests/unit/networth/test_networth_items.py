"""The shared item builder: a value with no holders recorded carries no shares."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.common.networth_contract import Kind
from pfm.common.networth_items import valued_item


def test_no_recorded_holders_means_no_shares() -> None:
    item = valued_item(
        module="m",
        record_kind="r",
        record_id=uuid.uuid4(),
        kind=Kind.OTHER_ASSET,
        label="x",
        day=dt.date(2026, 11, 30),
        value=Decimal("1.005"),
    )
    assert item.value_inr == Decimal("1.00") or item.value_inr == Decimal("1.01")
    assert item.shares == ()
