from decimal import Decimal

from pfm.cards.domain import interest


def test_estimate_matches_the_worked_example():
    e = interest.estimate_interest(Decimal("22280.00"), Decimal("3.75"), Decimal("18"))
    assert e.interest == Decimal("835.50")
    assert e.gst == Decimal("150.39")
    assert e.total == Decimal("985.89")


def test_negative_unpaid_gives_zero():
    assert interest.estimate_interest(Decimal("-5"), Decimal("3.75"), Decimal("18")).total == 0


def test_actual_vs_estimate_difference():
    c = interest.actual_vs_estimate(Decimal("900.00"), Decimal("835.50"))
    assert c.difference == Decimal("64.50")
