from __future__ import annotations

from decimal import Decimal

from pfm.tax.domain import slabs
from pfm.tax.domain.rules.model import RuleSet

from .conftest import D


def test_slab_tax_walks_the_bands(rules: RuleSet) -> None:
    old = rules.regimes["old"]
    s = old.slabs["default"]
    assert slabs.slab_tax(D(0), s) == 0
    assert slabs.slab_tax(D(100000), s) == 0
    assert slabs.slab_tax(D(300000), s) == 20000
    assert slabs.slab_tax(D(700000), s) == 20000 + 60000 + 30000


def test_slab_tax_stops_on_a_bounded_last_band() -> None:
    from pfm.tax.domain.rules.model import Slab

    bounded = (Slab(D(100), D("0.1")), Slab(D(200), D("0.2")))
    assert slabs.slab_tax(D(500), bounded) == 10 + 20


def test_age_band(rules: RuleSet) -> None:
    old, new = rules.regimes["old"], rules.regimes["new"]
    assert slabs.band_for(old, None) == "default"
    assert slabs.band_for(old, 59) == "default"
    assert slabs.band_for(old, 60) == "senior"
    assert slabs.band_for(new, 70) == "default"  # no senior band in the new regime


def test_rebate_full_then_marginal_relief_then_none(rules: RuleSet) -> None:
    new = rules.regimes["new"]
    assert slabs.rebate(D(300000), D(5000), new) == 5000
    assert slabs.rebate(D(500000), D(40000), new) == 25000
    # just above the threshold the tax cannot exceed the income above it
    assert slabs.rebate(D(510000), D(40000), new) == 30000
    assert slabs.rebate(D(900000), D(40000), new) == 0


def test_rebate_without_marginal_relief(content: dict, rules: RuleSet) -> None:
    from dataclasses import replace

    old = rules.regimes["old"]
    off = replace(old, rebate=replace(old.rebate, marginal_relief=False))
    assert slabs.rebate(D(210000), D(8000), off) == 0


def test_surcharge_bands_and_cess(rules: RuleSet) -> None:
    old = rules.regimes["old"]
    assert slabs.surcharge(D(5000000), D(100), old) == 0
    assert slabs.surcharge(D(5000001), D(100), old) == 10
    assert slabs.cess(D(1000), old) == 40


def test_rounding_only_where_named() -> None:
    assert slabs.round_to(D("1234.5"), None) == D("1234.5")
    assert slabs.round_to(D(1235), D(10)) == 1240
    assert slabs.round_to(D(1234), Decimal(10)) == 1230
