from decimal import Decimal as D

import pytest

from pfm.reporting.domain.formatting import (
    format_money,
    format_percent,
    group_indian,
    mask_number,
    money_string,
)


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        ("1", "1"),
        ("999", "999"),
        ("1000", "1,000"),
        ("123456", "1,23,456"),
        ("1234567", "12,34,567"),
        ("123456789", "12,34,56,789"),
        ("12345678", "1,23,45,678"),
    ],
)
def test_indian_grouping(digits, expected):
    assert group_indian(digits) == expected


def test_money_formats():
    assert format_money(D("1234567.891")) == "₹12,34,567.89"
    assert format_money(D("-1500")) == "-₹1,500.00"
    assert format_money(None) == "Unknown"
    assert format_money(D("1234.5"), "USD") == "$1,234.50"
    assert format_money(D("12.5"), "CHF") == "CHF 12.50"
    assert format_money(D("1000"), symbol=False) == "1,000.00"
    assert format_money(D("0.005")) == "₹0.01"


def test_wire_strings():
    assert money_string(None) is None
    assert money_string(D("1.005")) == "1.01"
    assert money_string(D("5")) == "5.00"


def test_masks_and_percent():
    assert mask_number("1234 5678 9012") == "••••9012"
    assert mask_number("") == ""
    assert mask_number(None) == ""
    assert mask_number("--") == ""
    assert format_percent(None) == "–"
    assert format_percent(D("12.34")) == "12.3%"
