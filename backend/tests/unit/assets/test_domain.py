"""Pure rules: capitalisation, depreciation, current value, coverage, suggestion, disposal."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.assets.domain import (
    capitalise,
    coverage,
    depreciation,
    disposal,
    reference,
    reminders,
    suggest,
    valuation,
)

D = Decimal
DAY = dt.date


def test_capitalisable_remaining() -> None:
    assert capitalise.capitalisable_remaining(D("100"), [D("30"), D("20")]) == D("50")
    assert capitalise.capitalisable_remaining(D("100"), [D("120")]) == D(0)


def test_check_amount() -> None:
    assert capitalise.check_amount(D("10"), D("10")) == D("10")
    with pytest.raises(capitalise.CapitaliseError) as low:
        capitalise.check_amount(D("0"), D("10"))
    assert low.value.code == "invalid_amount"
    with pytest.raises(capitalise.CapitaliseError) as high:
        capitalise.check_amount(D("11"), D("10"))
    assert high.value.code == "exceeds_remaining"


def test_components() -> None:
    capitalise.check_components([], D("10"))
    capitalise.check_components([("item_price", D("9")), ("tax", D("1"))], D("10"))
    for bad in ([("nope", D("10"))], [("tax", D("0"))], [("tax", D("9"))]):
        with pytest.raises(capitalise.CapitaliseError):
            capitalise.check_components(bad, D("10"))


def test_cost_of_nets_reversals() -> None:
    assert capitalise.cost_of([("reclassification", D("10")), ("reversal", D("4"))]) == D("6")
    assert capitalise.money(D("1.005")) == D("1.01")


def test_depreciation_example_from_the_spec() -> None:
    assert depreciation.depreciated_value(D("60000"), D("20"), 2) == D("38400.00")
    assert depreciation.depreciated_value(D("60000"), D("20"), 0) == D("60000.00")
    with pytest.raises(ValueError):
        depreciation.depreciated_value(D("1"), D("100"), 1)


def test_completed_years() -> None:
    assert depreciation.completed_years(DAY(2024, 5, 10), DAY(2026, 5, 9)) == 1
    assert depreciation.completed_years(DAY(2024, 5, 10), DAY(2026, 5, 10)) == 2
    assert depreciation.completed_years(DAY(2024, 5, 10), DAY(2020, 1, 1)) == 0
    assert depreciation.completed_years(DAY(2024, 2, 29), DAY(2025, 2, 28)) == 1


def stated(
    value: str, on: dt.date, method: str = "owner_valuation", order: int = 0
) -> valuation.StatedValue:
    return valuation.StatedValue(D(value), method, "listing", on, order)


def test_current_value_prefers_latest_stated() -> None:
    cv = valuation.current_value(
        [stated("100", DAY(2026, 1, 1)), stated("90", DAY(2026, 6, 1), order=1)],
        on=DAY(2026, 12, 1),
        cost=D("200"),
        purchase_date=DAY(2024, 1, 1),
        rate_pct=D("20"),
    )
    assert cv.value == D("90") and cv.method == "owner_valuation" and cv.known and not cv.stale


def test_stale_after_twelve_months() -> None:
    cv = valuation.current_value(
        [stated("100", DAY(2025, 1, 1))],
        on=DAY(2026, 2, 1),
        cost=None,
        purchase_date=None,
        rate_pct=None,
    )
    assert cv.stale
    same = valuation.current_value(
        [stated("100", DAY(2025, 1, 1))],
        on=DAY(2026, 1, 1),
        cost=None,
        purchase_date=None,
        rate_pct=None,
    )
    assert not same.stale
    day_after = valuation.current_value(
        [stated("100", DAY(2025, 1, 1))],
        on=DAY(2026, 1, 2),
        cost=None,
        purchase_date=None,
        rate_pct=None,
    )
    assert day_after.stale


def test_estimate_and_unknowns() -> None:
    est = valuation.current_value(
        [], on=DAY(2026, 12, 1), cost=D("60000"), purchase_date=DAY(2024, 11, 1), rate_pct=D("20")
    )
    assert est.value == D("38400.00") and est.method == "depreciation_estimate"
    future = valuation.current_value(
        [stated("1", DAY(2027, 1, 1))],
        on=DAY(2026, 1, 1),
        cost=None,
        purchase_date=None,
        rate_pct=None,
    )
    assert not future.known and future.value is None
    for kwargs, why in (
        ({"cost": None, "purchase_date": DAY(2024, 1, 1), "rate_pct": D("1")}, "cost"),
        ({"cost": D("5"), "purchase_date": None, "rate_pct": D("1")}, "date"),
        ({"cost": D("5"), "purchase_date": DAY(2024, 1, 1), "rate_pct": None}, "rate"),
    ):
        cv = valuation.current_value([], on=DAY(2026, 1, 1), **kwargs)  # type: ignore[arg-type]
        assert not cv.known and cv.value is None and why in cv.reason.lower()


def cov(kind: str, start: dt.date, end: dt.date | None, state: str = "active") -> coverage.CoverRow:
    return coverage.CoverRow(kind, "Maker", start, end, state)


def test_coverage_none_and_chain() -> None:
    assert coverage.coverage([], DAY(2026, 1, 1)).status == "none"
    rows = [
        cov("manufacturer_warranty", DAY(2025, 1, 10), DAY(2027, 1, 9)),
        cov("extended_warranty", DAY(2027, 1, 10), DAY(2029, 1, 9)),
    ]
    c = coverage.coverage(rows, DAY(2026, 1, 1))
    assert c.status == "covered" and c.next_end == DAY(2029, 1, 9)
    assert "then" in c.chain and "Extended warranty" in c.chain
    soon = coverage.coverage(rows, DAY(2028, 12, 1))
    assert soon.status == "expiring"
    assert coverage.coverage(rows, DAY(2030, 1, 1)).status == "expired"


def test_coverage_unknown_and_cancelled_and_future() -> None:
    assert (
        coverage.coverage([cov("amc", DAY(2025, 1, 1), None)], DAY(2026, 1, 1)).status == "unknown"
    )
    assert (
        coverage.coverage([cov("amc", DAY(2027, 1, 1), None)], DAY(2026, 1, 1)).status == "unknown"
    )
    assert (
        coverage.coverage(
            [cov("amc", DAY(2025, 1, 1), DAY(2030, 1, 1), "cancelled")], DAY(2026, 1, 1)
        ).status
        == "none"
    )
    future = coverage.coverage([cov("amc", DAY(2027, 1, 1), DAY(2028, 1, 1))], DAY(2026, 1, 1))
    assert future.status == "covered" and future.next_end == DAY(2028, 1, 1)
    gap = coverage.coverage(
        [
            cov("manufacturer_warranty", DAY(2024, 1, 1), DAY(2025, 1, 1)),
            cov("amc", DAY(2024, 6, 1), None),
        ],
        DAY(2026, 1, 1),
    )
    assert gap.status == "unknown"


def test_coverage_expired_when_a_cover_has_no_end_but_is_old() -> None:
    rows = [cov("manufacturer_warranty", DAY(2020, 1, 1), DAY(2021, 1, 1))]
    assert coverage.coverage(rows, DAY(2026, 1, 1)).status == "expired"


def test_reminders() -> None:
    assert reminders.reminder_date(DAY(2026, 12, 31), 30) == DAY(2026, 12, 1)
    assert reminders.is_due_window(DAY(2026, 12, 31), 30, DAY(2026, 12, 1), DAY(2026, 12, 2))
    assert not reminders.is_due_window(DAY(2026, 12, 31), 30, DAY(2026, 12, 2), DAY(2026, 12, 3))


def test_should_suggest() -> None:
    cat = uuid.uuid4()

    def rule(**kw: object) -> str | None:
        base: dict = dict(
            amount=D("20000"),
            threshold=D("10000"),
            category_id=cat,
            durable_category_ids=[cat],
            merchant_hit=False,
            capitalised=False,
            dismissed=False,
        )
        base.update(kw)
        return suggest.suggestion_reason(**base)

    assert rule() == "category"
    assert rule(merchant_hit=True) == "category_and_merchant"
    assert rule(category_id=None, merchant_hit=True) == "merchant"
    assert rule(category_id=uuid.uuid4()) is None
    assert rule(amount=D("9999.99")) is None
    assert rule(amount=D("10000")) == "category"
    assert rule(capitalised=True) is None and rule(dismissed=True) is None


def test_reference_data() -> None:
    assert reference.default_rate("electronics") == D("30")
    assert reference.default_rate("property") is None and reference.default_rate("other") is None
    assert reference.normalise_merchant("  croma,  Ltd. ") == "CROMA LTD"
    hit = reference.merchant_match("UPI-CROMA RETAIL 123")
    assert hit and hit[0] == "CROMA" and hit[2] == "electronics"
    assert reference.merchant_match("Local grocer") is None
    assert reference.looks_like_gold("Gold chain") and not reference.looks_like_gold("Fridge")
    assert "IKEA" in reference.durable_merchants()


def test_disposal_figures_from_the_spec() -> None:
    f = disposal.figures(D("320000"), D("800000"), D("280000"))
    assert f.ledger_result == D("-480000") and f.gain_loss == D("40000")
    labels = disposal.labels(f)
    assert "estimate" in labels["gain_loss"].lower()
    unknown = disposal.figures(D("320000"), D("800000"), None)
    assert unknown.gain_loss is None and "unknown" in disposal.labels(unknown)["gain_loss"].lower()
