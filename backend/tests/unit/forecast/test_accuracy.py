from decimal import Decimal

from pfm.forecast.domain import accuracy as ac
from pfm.forecast.domain.model import Projected
from tests.support.forecast_builders import D


def test_error_percent_and_within_range():
    m = ac.measure(Decimal(100000), Decimal(90000), Decimal(110000), Decimal(104000))
    assert (m.error, m.error_pct, m.within_range) == (4000, Decimal("0.038462"), True)
    out = ac.measure(Decimal(100), Decimal(90), Decimal(110), Decimal(200))
    assert not out.within_range
    zero = ac.measure(Decimal(100), Decimal(90), Decimal(110), Decimal(0))
    assert zero.error_pct is None and zero.error == -100


def test_not_enough_history_below_eight_then_figures():
    few = [ac.measure(Decimal(1), Decimal(0), Decimal(2), Decimal(1))] * 7
    s = ac.summary(few)
    assert s["enough"] is False and s["median_abs_error"] is None and s["measured"] == 7
    many = [ac.measure(Decimal(100), Decimal(95), Decimal(105), Decimal(100 + n)) for n in range(8)]
    s = ac.summary(many)
    assert (
        s["enough"]
        and s["median_abs_error"] == Decimal("3.5")
        and s["share_within_range"] == Decimal("0.750000")
    )
    zeros = [ac.measure(Decimal(5), Decimal(0), Decimal(9), Decimal(0))] * 8
    assert ac.summary(zeros)["median_abs_pct"] is None
    assert ac.zero() == 0


def _p(day, direction, amount, kind="obligation"):
    return Projected(
        day,
        "a",
        direction,
        Decimal(amount),
        Decimal(amount),
        Decimal(amount),
        "exact",
        "expected",
        kind,
        "r",
        "Item",
        "other",
        Decimal(0),
        Decimal(0),
    )


def test_miss_causes_unplanned_missing_and_late():
    projected = [
        _p(D(2026, 12, 5), "out", 1000),
        _p(D(2026, 12, 8), "out", 2000),
        _p(D(2026, 12, 10), "in", 50000),
        _p(D(2026, 12, 11), "out", 3, kind="variable_spend"),
    ]
    actual = [
        ("a", D(2026, 12, 6), "out", Decimal(1005), "paid"),
        ("a", D(2026, 12, 9), "out", Decimal(80000), "Car"),
        ("a", D(2026, 12, 9), "out", Decimal(10), "Tea"),
    ]
    causes = ac.miss_causes(projected, actual, Decimal(10000))
    assert [(c["kind"], c["label"]) for c in causes] == [
        ("did_not_occur", "Item"),
        ("late_income", "Item"),
        ("unplanned_outflow", "Car"),
    ]
