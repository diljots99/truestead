"""Gap statements are arithmetic and carry no advice (T063, SC-006)."""

from decimal import Decimal

import pytest

from pfm.health.domain import gap_templates as gt
from pfm.health.domain.defaults import DEFAULT_BANDS
from pfm.health.domain.gaps import gap, next_point
from pfm.health.domain.scoring import score
from pfm.health.domain.types import Key, Outcome, Scored
from tests.unit.health.fakes import default_settings

D = Decimal


def scored(key: Key, metric: str, basis: dict[str, Decimal] | None = None) -> Scored:
    o = Outcome(key, D(metric), "ratio", gap_basis=basis or {})
    others = [Outcome(k, None, "ratio") for k in Key if k is not key]
    total = score(
        [o, *others],
        default_settings(**{key.value: 100, "savings": 0 if key is not Key.SAVINGS else 100}),
    )
    return next(s for s in total.components if s.key is key)


def test_no_gap_at_the_top() -> None:
    assert gap(scored(Key.LIQUIDITY, "7"), DEFAULT_BANDS[Key.LIQUIDITY]) is None
    assert gap(scored(Key.DEBT, "0.1"), DEFAULT_BANDS[Key.DEBT]) is None


def test_unknown_has_no_gap() -> None:
    s = Scored(Key.SAVINGS, "unknown", Outcome(Key.SAVINGS, None, "ratio"), D(25))
    assert gap(s, DEFAULT_BANDS[Key.SAVINGS]) is None


def test_at_a_threshold_the_next_point_beyond_is_used() -> None:
    assert next_point(Key.SAVINGS, DEFAULT_BANDS[Key.SAVINGS], D("0.2"), D(75)).threshold == D(
        "0.30"
    )  # type: ignore[union-attr]
    assert next_point(Key.DEBT, DEFAULT_BANDS[Key.DEBT], D("0.3"), D(75)).threshold == D("0.2")  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("key", "metric", "basis", "change", "unit"),
    [
        (Key.SAVINGS, "0.25", {"income_monthly": D(100000)}, "5000.00", "inr"),
        (Key.INVESTMENTS, "0.3", {"investments": D(30), "total_assets": D(100)}, "20.00", "inr"),
        (Key.CREDIT_UTILISATION, "0.5", {"limit": D(1000)}, "200.00", "inr"),
        (Key.INSURANCE_COVER, "0.25", {"target": D(1000)}, "250.00", "inr"),
        (Key.CREDIT_SCORE, "720", {}, "30.00", "points"),
        (Key.GOAL_PROGRESS, "0.25", {"active": D(4), "on_track": D(1)}, "1", "count"),
    ],
)
def test_each_component_gap(
    key: Key, metric: str, basis: dict[str, Decimal], change: str, unit: str
) -> None:
    g = gap(scored(key, metric, basis), DEFAULT_BANDS[key])
    assert g is not None and g.change == D(change) and g.change_unit == unit
    assert not gt.violates(g.statement)


def test_every_template_and_statement_passes_the_deny_list() -> None:
    for key, template in gt.TEMPLATES.items():
        assert not gt.violates(template), key
        assert not gt.violates(gt.statement(key, D("0.3"), D("1234.5")))
    assert gt.violates("You should buy more")
    assert gt.violates("Consider a loan")


def test_rupee_and_percent_formatting() -> None:
    assert gt.rupees(D("300690")) == "₹3,00,690.00"
    assert gt.rupees(D("999.5")) == "₹999.50"
    assert gt.rupees(D("12345678.9")) == "₹1,23,45,678.90"
    assert gt.rupees(D("-1500")) == "-₹1,500.00"
    assert gt.percent(D("0.2")) == "20%"
    assert gt.plain(D("6.00")) == "6"
