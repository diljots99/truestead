import pytest

from pfm.cards.domain import charge_rules as cr


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ANNUAL FEE 2025", "annual_joining_fee"),
        ("Late payment fee", "late_fee"),
        ("OVERLIMIT CHARGE", "over_limit_fee"),
        ("EMI interest instalment 3/12", "emi_interest"),
        ("Foreclosure charges", "emi_processing_foreclosure_fee"),
        ("Cash advance fee", "cash_advance_fee"),
        ("Forex markup USD", "forex_markup"),
        ("Fuel surcharge waiver", "fuel_surcharge_waiver"),
        ("Fuel surcharge", "fuel_surcharge"),
        ("Finance charges", "interest_revolving"),
        ("IGST @18%", "tax_on_charge"),
        ("Cashback credit", "cashback"),
        ("Reward redemption", "reward_redemption"),
        ("Convenience fee", "other_fee"),
    ],
)
def test_seed_rules(text, expected):
    found = cr.classify(text)
    assert found is not None and found.charge_type == expected


def test_unmatched_line_is_not_classified():
    assert cr.classify("Coffee shop") is None


def test_custom_rules_and_unknown_type_rejected():
    rules = tuple(
        cr.parse_rules(
            [{"id": "x", "pattern": "zzz", "charge_type": "late_fee", "confidence": "low"}]
        )
    )
    assert cr.classify("a ZZZ b", rules).rule_id == "x"
    with pytest.raises(ValueError):
        cr.parse_rules([{"id": "y", "pattern": "a", "charge_type": "nope", "confidence": "low"}])


def test_benefits():
    assert cr.is_benefit("cashback") and not cr.is_benefit("late_fee")
