import datetime as dt
from decimal import Decimal as Dec

import pytest

from pfm.insurance.domain import policy as p
from pfm.insurance.domain.types import RuleError, treatment_for

OK = dict(
    provider_kind="self_paid", condition_text=None, term_start=None, term_end=None, sum_assured=None
)


def test_treatment_mapping():
    assert p.validate_policy(policy_type="ulip", **OK) == "savings"
    assert p.validate_policy(policy_type="term_life", **OK) == "protection"
    assert treatment_for("motor") == "protection"
    assert p.requires_asset_account("endowment") and not p.requires_asset_account("motor")


@pytest.mark.parametrize(
    "change",
    [
        {"policy_type": "boat"},
        {"policy_type": "motor", "provider_kind": "friend"},
        {"policy_type": "motor", "provider_kind": "employer"},
        {"policy_type": "motor", "provider_kind": "complimentary", "condition_text": "  "},
        {
            "policy_type": "motor",
            "term_start": dt.date(2026, 2, 1),
            "term_end": dt.date(2026, 1, 1),
        },
        {"policy_type": "motor", "sum_assured": Dec("-1")},
        {"policy_type": "motor", "currency": "USD"},
    ],
)
def test_invalid_policies(change):
    with pytest.raises(RuleError):
        p.validate_policy(**{**OK, **change})


def test_employer_with_condition_is_valid():
    assert (
        p.validate_policy(
            policy_type="group_health",
            **{**OK, "provider_kind": "employer", "condition_text": "valid while employed"},
        )
        == "protection"
    )


def test_nominee_shares():
    p.validate_nominee_shares([])
    p.validate_nominee_shares([Dec("60"), Dec("40")])
    p.validate_nominee_shares([Dec("33.333333"), Dec("33.333333"), Dec("33.333334")])
    with pytest.raises(RuleError):
        p.validate_nominee_shares([Dec("60"), Dec("30")])
    with pytest.raises(RuleError):
        p.validate_nominee_shares([Dec("100"), Dec("0")])


def test_frequency():
    p.validate_frequency("monthly")
    with pytest.raises(RuleError):
        p.validate_frequency("weekly")


def test_totals_exclude_unknown_sums():
    items = [
        p.CoverItem("a", "term_life", Dec("1000")),
        p.CoverItem("b", "term_life", Dec("500")),
        p.CoverItem("c", "motor", None),
        p.CoverItem("d", "motor", Dec("0")),
    ]
    totals = p.totals_by_type(items)
    assert totals.by_type == {"term_life": Dec("1500"), "motor": Dec("0")}
    assert totals.unknown == ("c",)
