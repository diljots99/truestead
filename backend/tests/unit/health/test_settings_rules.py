from decimal import Decimal

import pytest

from pfm.health.domain import attribution
from pfm.health.domain import settings_rules as rules
from pfm.health.domain.defaults import DEFAULT_WEIGHTS
from pfm.health.domain.types import ALL_KEYS, BandPoint, Key

D = Decimal


def test_defaults_are_valid() -> None:
    rules.validate_weights(DEFAULT_WEIGHTS)


def test_total_must_be_exactly_100_and_reports_the_difference() -> None:
    w = {**DEFAULT_WEIGHTS, Key.SAVINGS: D(24)}
    with pytest.raises(rules.SettingsError) as exc:
        rules.validate_weights(w)
    assert exc.value.difference == D(-1) and "1 under 100" in str(exc.value)
    over = {**DEFAULT_WEIGHTS, Key.SAVINGS: D(26)}
    with pytest.raises(rules.SettingsError, match="over"):
        rules.validate_weights(over)


def test_weights_need_every_key_in_range_and_a_main_component() -> None:
    with pytest.raises(rules.SettingsError, match="every component"):
        rules.validate_weights({Key.SAVINGS: D(100)})
    with pytest.raises(rules.SettingsError, match="0 to 100"):
        rules.validate_weights({**DEFAULT_WEIGHTS, Key.SAVINGS: D(-5), Key.DEBT: D(105)})
    only_optional = {k: D(0) for k in ALL_KEYS} | {Key.CREDIT_SCORE: D(100)}
    with pytest.raises(rules.SettingsError, match="main"):
        rules.validate_weights(only_optional)


def test_bands_validation_wraps_errors() -> None:
    with pytest.raises(rules.SettingsError):
        rules.validate_bands(Key.SAVINGS, [BandPoint(D(0), D(0))])
    rules.validate_bands(Key.SAVINGS, [BandPoint(D(0), D(0)), BandPoint(D(1), D(100))])


def test_split_change_sums_exactly() -> None:
    parts = attribution.split_change({"a": D("-1.4"), "b": D("-0.4"), "c": D("0.3")}, -2)
    assert sum(parts.values()) == -2
    parts = attribution.split_change({"a": D("0.6"), "b": D("0.6")}, 1)
    assert sum(parts.values()) == 1
