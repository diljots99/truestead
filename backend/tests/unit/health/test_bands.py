from decimal import Decimal

import pytest

from pfm.health.domain import bands
from pfm.health.domain.defaults import DEFAULT_BANDS
from pfm.health.domain.types import BandPoint, Key

D = Decimal


def pts(*pairs: tuple[str, str]) -> list[BandPoint]:
    return [BandPoint(D(a), D(b)) for a, b in pairs]


@pytest.mark.parametrize(
    ("key", "metric", "expected"),
    [
        (Key.SAVINGS, "0.25", "87.5"),
        (Key.SAVINGS, "-0.5", "0"),
        (Key.SAVINGS, "0.9", "100"),
        (Key.SAVINGS, "0.20", "75"),
        (Key.LIQUIDITY, "6", "100"),
        (Key.LIQUIDITY, "0", "0"),
        (Key.DEBT, "0.1", "100"),
        (Key.DEBT, "0.9", "0"),
        (Key.DEBT, "0.30", "75"),
    ],
)
def test_default_bands(key: Key, metric: str, expected: str) -> None:
    assert bands.score_for(DEFAULT_BANDS[key], D(metric)) == D(expected)


def test_worked_examples() -> None:
    debt = bands.score_for(DEFAULT_BANDS[Key.DEBT], D(49115) / D(180000))
    assert round(debt, 1) == D("81.8")
    liq = bands.score_for(DEFAULT_BANDS[Key.LIQUIDITY], D(354000) / D(109115))
    assert round(liq, 1) == D("63.3")


def test_defaults_are_valid() -> None:
    for key, points in DEFAULT_BANDS.items():
        bands.validate(key, points)


@pytest.mark.parametrize(
    ("key", "points"),
    [
        (Key.SAVINGS, pts(("0", "0"))),
        (Key.SAVINGS, pts(("0", "0"), ("0", "50"))),
        (Key.SAVINGS, pts(("0", "0"), ("1", "101"))),
        (Key.SAVINGS, pts(("0", "-1"), ("1", "5"))),
        (Key.SAVINGS, pts(("0", "50"), ("1", "10"))),
        (Key.DEBT, pts(("0", "10"), ("1", "50"))),
    ],
)
def test_invalid_bands_are_refused(key: Key, points: list[BandPoint]) -> None:
    with pytest.raises(bands.BandError):
        bands.validate(key, points)
