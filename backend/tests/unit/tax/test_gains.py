from __future__ import annotations

import datetime as dt

from pfm.tax.domain import gains
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import GainItem

from .conftest import D


def g(asset: str, acq: str, sold: str, proceeds: int, cost: int, label: str = "x") -> GainItem:
    return GainItem(label, asset, acq, sold, D(proceeds), D(cost))


def test_months_held() -> None:
    assert gains.months_held(dt.date(2090, 1, 31), dt.date(2090, 2, 28)) == 0
    assert gains.months_held(dt.date(2090, 1, 15), dt.date(2091, 1, 15)) == 12
    assert gains.months_held(dt.date(2091, 1, 15), dt.date(2090, 1, 15)) == 0


def test_classification_by_holding_period(rules: RuleSet) -> None:
    short = gains.classify(g("listed_equity", "2090-01-01", "2090-06-01", 1, 0), rules)
    long = gains.classify(g("listed_equity", "2088-01-01", "2090-06-01", 1, 0), rules)
    assert short and short.id == "cg_listed_short"
    assert long and long.id == "cg_listed_long"
    assert gains.classify(g("nothing", "2088-01-01", "2090-06-01", 1, 0), rules) is None


def test_rule_in_force_on_the_sale_date(content: dict, rules: RuleSet) -> None:
    from pfm.tax.domain.rules import model

    content["capital_gains"][0]["effective_to"] = "2090-03-31"
    content["capital_gains"][1]["effective_from"] = "2090-04-01"
    rs = model.parse(content)
    early = g("listed_equity", "2090-01-01", "2090-03-01", 1, 0)
    late = g("listed_equity", "2090-02-01", "2090-05-01", 1, 0)
    assert gains.classify(early, rs).id == "cg_listed_short"  # type: ignore[union-attr]
    assert gains.classify(late, rs) is None  # gap: no rule covers it, flagged by the engine
    old_hold = g("listed_equity", "2089-01-01", "2090-05-01", 1, 0)
    assert gains.classify(old_hold, rs).id == "cg_listed_long"  # type: ignore[union-attr]


def test_short_loss_offsets_long_gain_but_not_the_reverse(rules: RuleSet) -> None:
    items = (
        g("listed_equity", "2090-01-01", "2090-06-01", 0, 30000),  # short loss 30000
        g("listed_equity", "2088-01-01", "2090-06-01", 200000, 0),  # long gain 200000
    )
    out = gains.compute(items, rules)
    by = {r.rule.id: r for r in out.results}
    assert by["cg_listed_short"].net == 0
    assert by["cg_listed_long"].net == 170000
    assert by["cg_listed_long"].taxable == 70000  # exemption 100000
    assert out.carry_forward == 0
    reverse = gains.compute(
        (
            g("listed_equity", "2088-01-01", "2090-06-01", 0, 50000),  # long loss
            g("listed_equity", "2090-01-01", "2090-06-01", 80000, 0),  # short gain
        ),
        rules,
    )
    assert {r.rule.id: r.net for r in reverse.results} == {
        "cg_listed_short": 80000,
        "cg_listed_long": -50000,
    }
    assert reverse.carry_forward == 50000


def test_losses_brought_forward_and_leftover(rules: RuleSet) -> None:
    items = (g("other", "2090-01-01", "2090-06-01", 10000, 0),)
    out = gains.compute(items, rules, D(25000))
    assert out.results[0].net == 0
    assert out.carry_forward == 15000
    none = gains.compute((), rules, D(5))
    assert none.carry_forward == 5 and none.results == ()


def test_loss_with_no_gain_to_absorb_it(rules: RuleSet) -> None:
    out = gains.compute((g("other", "2090-01-01", "2090-06-01", 0, 400),), rules)
    assert out.carry_forward == 400
    assert out.results[0].taxable == 0


def test_one_loss_absorbed_by_two_gain_buckets(rules: RuleSet) -> None:
    items = (
        g("other", "2090-01-01", "2090-06-01", 0, 30000),  # short loss
        g("listed_equity", "2088-01-01", "2090-06-01", 20000, 0),  # long gain
        g("other", "2088-01-01", "2090-06-01", 20000, 0),  # long gain
    )
    out = gains.compute(items, rules)
    assert sorted(r.net for r in out.results) == [0, 0, 10000]
    assert out.carry_forward == 0


def test_brought_forward_skips_buckets_with_no_gain(rules: RuleSet) -> None:
    out = gains.compute((g("other", "2090-01-01", "2090-06-01", 0, 400),), rules, D(5))
    assert out.carry_forward == 405
