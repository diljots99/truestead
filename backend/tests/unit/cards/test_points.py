import datetime as dt

from pfm.cards.domain import points


def test_chain():
    assert points.chain_ok(1000, 200, 100, 50, 1050)
    assert not points.chain_ok(1000, 200, None, None, 1100)
    assert points.chain_ok(None, 5, 0, 0, 7)  # cannot be checked, not a break
    assert points.chain_ok(10, None, None, None, 10)


def test_continuity():
    assert points.continues(1050, 1050) is True
    assert points.continues(1050, 1000) is False
    assert points.continues(None, 1000) is None


def test_expiring_soon_window():
    today = dt.date(2026, 11, 30)
    assert points.expiring_soon(dt.date(2026, 12, 15), today)
    assert not points.expiring_soon(dt.date(2027, 3, 1), today)
    assert not points.expiring_soon(dt.date(2026, 11, 1), today)
    assert not points.expiring_soon(None, today)
