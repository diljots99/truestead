"""T012: Money is exact, refuses floats, checks INR scale and rounds half-up only at boundaries."""

from decimal import Decimal

import pytest

from pfm.common.decimal_context import round_half_up, scale_for
from pfm.common.money import CurrencyMismatch, Money, MoneyError, TooManyDecimals


@pytest.mark.parametrize("value", ["450.00", 450, Decimal("450.00"), "4,50.00", " 450 "])
def test_builds_from_str_int_decimal(value: object) -> None:
    assert Money(value).amount == Decimal("450")


@pytest.mark.parametrize("value", [450.0, 0.1, True])
def test_float_and_bool_raise_type_error(value: object) -> None:
    with pytest.raises(TypeError):
        Money(value)


@pytest.mark.parametrize("value", [None, [1], object()])
def test_other_types_raise(value: object) -> None:
    with pytest.raises(TypeError):
        Money(value)


@pytest.mark.parametrize("value", ["abc", "NaN", "Infinity", ""])
def test_non_numbers_and_non_finite_rejected(value: str) -> None:
    with pytest.raises(MoneyError):
        Money(value)


@pytest.mark.parametrize("currency", ["inr", "IN", "INRR", 3])
def test_bad_currency_rejected(currency: object) -> None:
    with pytest.raises(MoneyError):
        Money("1", currency)  # type: ignore[arg-type]


def test_inr_allows_two_decimals_and_trailing_zeros() -> None:
    assert Money("450.10").check_scale().amount == Decimal("450.10")
    assert Money("450.1000").check_scale().amount == Decimal("450.1000")


def test_inr_rejects_three_decimals_instead_of_rounding() -> None:
    with pytest.raises(TooManyDecimals):
        Money("450.125").check_scale()


def test_jpy_has_no_decimals_and_unknown_currency_defaults_to_two() -> None:
    assert scale_for("JPY") == 0
    assert scale_for("XYZ") == 2
    with pytest.raises(TooManyDecimals):
        Money("10.5", "JPY").check_scale()


def test_add_subtract_negate_compare() -> None:
    a, b = Money("100.10"), Money("0.20")
    assert (a + b).amount == Decimal("100.30")
    assert (a - b).amount == Decimal("99.90")
    assert (-a).amount == Decimal("-100.10")
    assert b < a
    assert Money(0).is_zero() and not Money(0).is_positive() and a.is_positive()
    assert Money.zero("USD") == Money(0, "USD")


def test_currency_mismatch() -> None:
    with pytest.raises(CurrencyMismatch):
        Money("1", "INR") + Money("1", "USD")


def test_combining_with_non_money_is_a_type_error() -> None:
    with pytest.raises(TypeError):
        Money("1") + 1  # type: ignore[operator]


def test_round_half_up_at_boundaries_not_bankers() -> None:
    assert round_half_up(Decimal("2.345"), 2) == Decimal("2.35")
    assert round_half_up(Decimal("2.335"), 2) == Decimal("2.34")
    assert round_half_up(Decimal("-2.345"), 2) == Decimal("-2.35")
    assert Money("33.335").rounded().amount == Decimal("33.34")


def test_as_string_uses_currency_scale() -> None:
    assert Money("450").as_string() == "450.00"
    assert Money("10", "JPY").as_string() == "10"
