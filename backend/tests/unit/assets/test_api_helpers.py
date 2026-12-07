"""The request helpers refuse bad input in plain words."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.assets.api import common
from pfm.common.problems import Problem


def test_dec_day_uid_accept_good_and_blank_input() -> None:
    assert common.dec({"amount": "5.50"}) == Decimal("5.50")
    assert common.dec("") is None
    assert common.day("2026-12-31") == dt.date(2026, 12, 31)
    assert common.day(None) is None
    some = uuid.uuid4()
    assert common.uid(str(some)) == some
    assert common.uid("") is None
    assert common.need_day("2026-01-02") == dt.date(2026, 1, 2)
    assert common.need_uid(str(some)) == some


@pytest.mark.parametrize(
    "call",
    [
        lambda: common.dec(None, "sale_price", required=True),
        lambda: common.dec("abc"),
        lambda: common.day(None, "disposal_date", required=True),
        lambda: common.day("31/12/2026"),
        lambda: common.uid("nope"),
        lambda: common.need_uid(None, "asset_id"),
    ],
)
def test_bad_input_is_refused(call: object) -> None:
    with pytest.raises(Problem):
        call()  # type: ignore[operator]
