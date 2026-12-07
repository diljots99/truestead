# ruff: noqa: F811
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.application.membership import actor_for
from pfm.tax.application import errors, estimates
from pfm.tax.domain.types import DeductionItem, SalaryItem
from tests.support.tax import FY, approved, audit, fakes, person, publish  # noqa: F401

pytestmark = pytest.mark.django_db
D = Decimal


def test_estimate_has_both_regimes_label_and_rule_set(
    household: Any, person: Any, approved: Any, fakes: Any
) -> None:
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(1200000))]
    fakes.ledger.deduction_rows = [DeductionItem("PPF", "ppf", D(100000))]
    actor = actor_for(household["owner"].pk)
    live = estimates.live(actor, person, FY, dt.date(2090, 10, 1))
    body = live.estimate
    assert body["assessment_year"] == "2091-92"
    assert "estimate" in body["label"] and "chartered accountant" in body["label"]
    assert body["rule_set"]["approval_state"] == "owner_approved"
    assert body["comparison"]["lower_regime"] in ("old", "new")
    assert "No date of birth" in " ".join(body["provisional_reasons"])
    assert body["old"]["total_tax"]["amount"] != body["new"]["total_tax"]["amount"]


def test_no_estimate_without_an_approved_rule_set(household: Any, person: Any, fakes: Any) -> None:
    actor = actor_for(household["owner"].pk)
    with pytest.raises(errors.NoApprovedRuleSet):
        estimates.live(actor, person, FY)


def test_unapproved_published_version_is_not_used(household: Any, person: Any, fakes: Any) -> None:
    publish(household, approve=False)
    with pytest.raises(errors.NoApprovedRuleSet):
        estimates.live(actor_for(household["owner"].pk), person, FY)
