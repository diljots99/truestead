import datetime as dt
from decimal import Decimal

from pfm.cards.domain import utilisation as u

T = Decimal(30)


def test_limit_on_picks_the_version_in_force():
    versions = [(dt.date(2026, 1, 1), Decimal(100000)), (dt.date(2026, 6, 1), None)]
    assert u.limit_on(versions, dt.date(2025, 12, 31)) is None
    assert u.limit_on(versions, dt.date(2026, 3, 1)) == 100000
    assert u.limit_on(versions, dt.date(2026, 7, 1)) is None


def test_over_threshold_and_within():
    over = u.utilisation(Decimal(45000), Decimal(100000), T)
    assert (over.percent, over.state) == (Decimal("45.00"), "over")
    within = u.utilisation(Decimal(15000), Decimal(200000), T)
    assert (within.percent, within.state) == (Decimal("7.50"), "within")
    assert u.utilisation(Decimal(30000), Decimal(100000), T).state == "within"  # exactly 30%


def test_unknown_limit_is_never_zero_percent():
    for limit in (None, Decimal(0)):
        x = u.utilisation(Decimal(500), limit, T)
        assert (x.percent, x.state) == (None, "unknown")


def test_overall_excludes_unknown_cards():
    items = [
        ("a", u.utilisation(Decimal(45000), Decimal(100000), T)),
        ("b", u.utilisation(Decimal(15000), Decimal(200000), T)),
        ("c", u.utilisation(Decimal(9000), None, T)),
    ]
    o = u.overall(items)
    assert (o.used, o.limit, o.percent, o.excluded) == (
        Decimal(60000),
        Decimal(300000),
        Decimal("20.00"),
        ("c",),
    )
    assert u.overall([("c", u.utilisation(Decimal(1), None, T))]).percent is None
