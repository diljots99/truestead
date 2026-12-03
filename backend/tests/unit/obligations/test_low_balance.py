"""T120: low-balance rule."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as Dec

from pfm.obligations.domain.low_balance import AutopayItem, amount_used, check

TODAY = dt.date(2026, 11, 30)
FRESH = dt.date(2026, 11, 29)


def test_amount_used_prefers_amount_then_mandate_then_estimate() -> None:
    assert amount_used(AutopayItem(Dec(5), Dec(9), Dec(7))) == Dec(5)
    assert amount_used(AutopayItem(None, Dec(9), Dec(7))) == Dec(9)
    assert amount_used(AutopayItem(None, None, Dec(7))) == Dec(7)
    assert amount_used(AutopayItem(None)) is None


def test_shortfall_warns() -> None:
    result = check([AutopayItem(Dec(600)), AutopayItem(Dec(500))], Dec(1000), FRESH, TODAY)
    assert (result.total, result.shortfall, result.warn, result.stale) == (
        Dec(1100),
        Dec(100),
        True,
        False,
    )


def test_sufficient_balance_is_silent_but_stale_balance_warns() -> None:
    ok = check([AutopayItem(Dec(500))], Dec(1000), FRESH, TODAY)
    assert not ok.warn and ok.shortfall == 0
    stale = check([AutopayItem(Dec(500))], Dec(1000), dt.date(2026, 11, 1), TODAY)
    assert stale.warn and stale.stale and stale.shortfall == 0


def test_unknown_amounts_are_counted_and_excluded() -> None:
    result = check([AutopayItem(None), AutopayItem(Dec(10))], Dec(5), FRESH, TODAY)
    assert (result.unknown_count, result.total, result.shortfall) == (1, Dec(10), Dec(5))


def test_unknown_balance_never_warns() -> None:
    result = check([AutopayItem(Dec(10))], None, None, TODAY)
    assert result.balance_unknown and not result.warn and result.stale
