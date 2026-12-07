# ruff: noqa: F811
"""End-to-end API behaviour of the tax planner on the invented (synthetic) rule set."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.tax.application import rulesets
from pfm.tax.domain.types import DeductionItem, SalaryItem, SourceRef
from tests.support.tax import FY, approved, audit, fakes, person, publish, synthetic, tax_client  # noqa: F401
from tests.support.tax_api import get, post, put

pytestmark = pytest.mark.django_db
D = Decimal
ASOF = "2090-10-01"


def pid(person: Any) -> str:
    return f"/people/{person}"


def seed(fakes: Any) -> None:
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(1200000))]
    fakes.ledger.deduction_rows = [
        DeductionItem("PPF", "ppf", D(100000), source_refs=(SourceRef("ledger", "entry", "e1"),)),
        DeductionItem(
            "Charity", "unclassified", D(5000), source_refs=(SourceRef("ledger", "entry", "e2"),)
        ),
    ]


def test_years_before_and_after_approval(tax_client: Any, household: Any) -> None:
    rows = get(tax_client, "/years").json()["items"]
    assert rows and not any(r["estimable"] for r in rows)
    publish(household)  # approves AY 2091
    rows = get(tax_client, "/years").json()["items"]
    assert any(r["financial_year"] == FY and r["estimable"] for r in rows)


def test_estimate_refused_without_rules_with_a_link(
    tax_client: Any, person: Any, fakes: Any
) -> None:
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY)
    assert r.status_code == 409 and r.json()["code"] == "no-approved-rule-set"
    assert r.json()["links"][0]["href"].endswith("/rule-set-drafts")


def test_profile_masks_pan_and_nonresident_gets_no_estimate(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    r = put(
        tax_client,
        f"{pid(person)}/profile",
        {
            "residential_status": "resident",
            "interest_basis": "receipt",
            "pan": "ABCDE1234F",
            "date_of_birth": "1980-01-01",
        },
    )
    assert r.status_code == 200 and r.json()["pan_masked"] == "XXXXXX234F"
    assert "ABCDE1234F" not in str(get(tax_client, f"{pid(person)}/profile").json())
    keep = put(
        tax_client,
        f"{pid(person)}/profile",
        {"residential_status": "resident", "interest_basis": "accrual"},
    )
    assert keep.json()["pan_masked"] == "XXXXXX234F"  # a profile edit keeps the stored PAN
    bad = put(
        tax_client,
        f"{pid(person)}/profile",
        {"residential_status": "resident", "interest_basis": "receipt", "pan": "nope"},
    )
    assert bad.status_code == 422
    bad = put(
        tax_client,
        f"{pid(person)}/profile",
        {"residential_status": "alien", "interest_basis": "receipt"},
    )
    assert bad.status_code == 422
    put(
        tax_client,
        f"{pid(person)}/profile",
        {"residential_status": "other", "interest_basis": "receipt"},
    )
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY)
    assert r.status_code == 409 and r.json()["code"] == "residential-status-not-supported"


def test_default_profile_before_any_is_saved(tax_client: Any, person: Any) -> None:
    r = get(tax_client, f"{pid(person)}/profile").json()
    assert r["residential_status"] == "resident" and r["pan_masked"] is None


def test_owner_entries_lifecycle(tax_client: Any, person: Any, fakes: Any) -> None:
    url = f"{pid(person)}/owner-entries"
    made = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "other_income",
            "label": "Rent",
            "amount": {"amount": "5000", "currency": "INR"},
        },
    )
    assert made.status_code == 201 and made.json()["status"] == "owner_entered"
    edited = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "other_income",
            "label": "Rent",
            "amount": "6000",
            "supersedes_id": made.json()["id"],
        },
    )
    assert edited.status_code == 201
    rows = get(tax_client, url, financial_year=FY).json()["items"]
    assert [r["amount"]["amount"] for r in rows] == ["6000.00"]
    post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "other_income",
            "label": "Rent",
            "supersedes_id": edited.json()["id"],
            "deleted": True,
        },
    )
    assert get(tax_client, url, financial_year=FY).json()["items"] == []
    landlord = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "landlord",
            "label": "Landlord",
            "landlord_pan": "ABCDE1234F",
        },
    )
    assert landlord.json()["landlord_pan_masked"] == "XXXXXX234F" and "ABCDE" not in str(
        landlord.json()
    )
    for body in (
        {"financial_year": FY, "kind": "bogus", "label": "x"},
        {
            "financial_year": FY,
            "kind": "loss_carry_forward",
            "label": "x",
            "amount": "1",
            "attrs": {},
        },
        {"financial_year": FY, "kind": "exemption_input", "label": "x", "amount": "1"},
        {"financial_year": FY, "kind": "landlord", "label": "x", "landlord_pan": "bad"},
        {"financial_year": FY, "kind": "other_income", "label": "x", "amount": "-1"},
        {"financial_year": FY, "kind": "other_income", "label": "x", "amount": "abc"},
    ):
        assert post(tax_client, url, body).status_code == 422, body
    missing = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "other_income",
            "label": "x",
            "supersedes_id": str(uuid.uuid4()),
        },
    )
    assert missing.status_code == 404
    assert get(tax_client, url).status_code == 422  # financial_year is required
    assert get(tax_client, url, financial_year="x").status_code == 422


def test_manual_form16_must_tie_out(tax_client: Any, person: Any, fakes: Any) -> None:
    url = f"{pid(person)}/owner-entries"
    ok = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "gross_salary",
            "label": "Acme",
            "amount": "900000",
            "attrs": {"tds_by_quarter": ["10", "20"], "total_tds": "30"},
        },
    )
    assert ok.status_code == 201
    bad = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "gross_salary",
            "label": "Acme",
            "amount": "900000",
            "attrs": {"tds_by_quarter": ["10", "20"], "total_tds": "99"},
        },
    )
    assert bad.status_code == 422 and bad.json()["code"] == "tie-out-failed"
    odd = post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "gross_salary",
            "label": "Acme",
            "amount": "900000",
            "attrs": {"tds_by_quarter": ["x"]},
        },
    )
    assert odd.status_code == 422


def test_estimate_and_drilldown(tax_client: Any, person: Any, approved: Any, fakes: Any) -> None:
    seed(fakes)
    fakes.loans.differences = ["Lender certificate differs by 100"]
    fakes.deposits.joint = ["Joint FD"]
    fakes.deposits.foreign = []
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY, as_of=ASOF)
    assert r.status_code == 200
    body = r.json()
    assert body["assessment_year"] == "2091-92" and "estimate" in body["label"]
    assert body["needs_confirmation"][0]["kind"] == "joint_share_unknown"
    assert any(f["kind"] == "interest_certificate_difference" for f in body["flags_for_ca"])
    line = body["old"]["heads"][0]["lines"][0]
    assert line["status"] and line["section"] == "salary"
    ded = next(d for d in body["old"]["deductions"] if d["section"] == "s_invest")
    src = get(
        tax_client,
        f"{pid(person)}/estimate/lines/{ded['id']}/sources",
        financial_year=FY,
        as_of=ASOF,
    )
    assert src.json()["items"][0]["id"] == "e1"
    assert (
        get(tax_client, f"{pid(person)}/estimate/lines/nope/sources", financial_year=FY).status_code
        == 404
    )
    assert (
        get(tax_client, f"{pid(person)}/estimate", financial_year=FY, as_of="bad").status_code
        == 422
    )


def test_estimate_with_form16_projection_and_owner_inputs(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    from pfm.tax.domain.documents import Form16

    fakes.documents.forms = [
        Form16("Acme", FY, D(900000), {"e_travel": D(30000)}, (D(1), D(1)), D(2))
    ]
    fakes.forecast.projected = D(100000)
    url = f"{pid(person)}/owner-entries"
    post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "loss_carry_forward",
            "label": "Old loss",
            "amount": "1000",
            "attrs": {"head": "business"},
        },
    )
    post(
        tax_client,
        url,
        {
            "financial_year": FY,
            "kind": "exemption_input",
            "label": "x",
            "amount": "500",
            "attrs": {"exemption_id": "e_travel"},
        },
    )
    post(
        tax_client,
        url,
        {"financial_year": FY, "kind": "rent_paid", "label": "Rent", "amount": "120000"},
    )
    post(tax_client, url, {"financial_year": FY, "kind": "landlord", "label": "L", "amount": "100"})
    post(
        tax_client,
        url,
        {"financial_year": FY, "kind": "business_income", "label": "Shop", "amount": "10000"},
    )
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY, as_of=ASOF).json()
    kinds = {f["kind"] for f in r["flags_for_ca"]} | {f["kind"] for f in r["needs_confirmation"]}
    assert "missing_landlord_pan" in kinds and "other" in kinds
    assert not any("projected" in p for p in r["provisional_reasons"])  # a Form 16 covers the year


def test_estimate_projection_without_form16(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    fakes.forecast.projected = D(100000)
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(500000))]
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY, as_of=ASOF).json()
    assert any("projected" in p for p in r["provisional_reasons"])
    line = next(ln for h in r["old"]["heads"] for ln in h["lines"] if "Projected" in ln["label"])
    assert line["projected"]["amount"] == "100000.00" and line["actual_to_date"]["amount"] == "0.00"
    empty_year = get(tax_client, f"{pid(person)}/estimate", financial_year=FY).json()
    assert empty_year["basis_date"]


def test_no_salary_is_provisional(tax_client: Any, person: Any, approved: Any, fakes: Any) -> None:
    r = get(tax_client, f"{pid(person)}/estimate", financial_year=FY).json()
    assert any("No salary" in p for p in r["provisional_reasons"])


def test_deductions_and_classification(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    seed(fakes)
    r = get(tax_client, f"{pid(person)}/deductions", financial_year=FY).json()
    invest = next(s for s in r["items"] if s["section"] == "s_invest")
    assert invest["claimed"]["amount"] == "100000.00" and invest["room"]["amount"] == "50000.00"
    pe = next(s for s in r["items"] if s["section"] == "possibly_eligible")
    assert pe["items"][0]["state"] == "possibly_eligible"
    src = pe["items"][0]["source_ref"]
    done = post(
        tax_client,
        f"{pid(person)}/deductions/classify?financial_year={FY}",
        {"source_ref": src, "decision": "confirmed", "section": "s_donation"},
    )
    assert done.status_code == 200
    donation = next(s for s in done.json()["items"] if s["section"] == "s_donation")
    assert donation["allowed"]["amount"] == "5000.00"
    assert not any(s["section"] == "possibly_eligible" for s in done.json()["items"])
    again = post(
        tax_client,
        f"{pid(person)}/deductions/classify?financial_year={FY}",
        {"source_ref": src, "decision": "rejected"},
    )
    assert (
        next(s for s in again.json()["items"] if s["section"] == "s_donation")["allowed"]["amount"]
        == "0.00"
    )
    for body in (
        {"source_ref": src, "decision": "maybe"},
        {"source_ref": {}, "decision": "rejected"},
        {"source_ref": src, "decision": "confirmed", "section": "nope"},
    ):
        assert (
            post(
                tax_client, f"{pid(person)}/deductions/classify?financial_year={FY}", body
            ).status_code
            == 422
        )


def test_payments_paid_and_advance_tax(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    seed(fakes)
    fakes.ledger.tds = [
        __import__("pfm.tax.application.ports", fromlist=["x"]).TaxDeducted(
            "tds_salary", "Acme", D(20000), "ledger", "salary:acme"
        )
    ]
    ref = fakes.ledger.add_entry("pay1", 40000, dt.date(2090, 6, 10))
    url = f"{pid(person)}/payments?financial_year={FY}"
    made = post(tax_client, url, {"kind": "advance_tax", "ledger_entry_ref": ref.as_dict()})
    assert made.status_code == 201 and made.json()["amount"]["amount"] == "40000.00"
    assert (
        post(
            tax_client, url, {"kind": "advance_tax", "ledger_entry_ref": ref.as_dict()}
        ).status_code
        == 409
    )
    assert (
        post(tax_client, url, {"kind": "bogus", "ledger_entry_ref": ref.as_dict()}).status_code
        == 422
    )
    assert post(tax_client, url, {"kind": "advance_tax", "ledger_entry_ref": {}}).status_code == 422
    ghost = SourceRef("ledger", "entry", "ghost").as_dict()
    assert (
        post(tax_client, url, {"kind": "advance_tax", "ledger_entry_ref": ghost}).status_code == 422
    )
    bad = post(
        tax_client,
        url,
        {
            "kind": "advance_tax",
            "ledger_entry_ref": SourceRef("ledger", "entry", "x").as_dict(),
            "instalment_id": str(uuid.uuid4()),
        },
    )
    assert bad.status_code in (404, 422)
    paid = get(tax_client, f"{pid(person)}/paid", financial_year=FY, as_of=ASOF).json()
    assert paid["total_paid"]["amount"] == "60000.00" and "estimate" in paid["label"]
    kinds = {x["kind"] for x in paid["lines"]}
    assert {"tds_salary", "advance_tax"} <= kinds
    sched = get(tax_client, f"{pid(person)}/advance-tax", financial_year=FY, as_of=ASOF).json()
    assert sched["applies"] and len(sched["instalments"]) == 4
    first = post(tax_client, f"{pid(person)}/advance-tax?financial_year={FY}&as_of={ASOF}")
    assert first.status_code == 200
    calls = fakes.obligations.calls
    again = post(tax_client, f"{pid(person)}/advance-tax?financial_year={FY}&as_of={ASOF}")
    assert fakes.obligations.calls >= calls and len(fakes.obligations.created) == len(
        set(fakes.obligations.created)
    )
    refs = [i["obligation_ref"] for i in again.json()["instalments"] if i["obligation_ref"]]
    assert len({r["id"] for r in refs}) == len(refs)
    from pfm.tax.infrastructure import models as m

    assert m.AdvanceInstalment.objects.count() == 4  # no duplicates after a second run
    linked = post(
        tax_client,
        url,
        {
            "kind": "self_assessment",
            "ledger_entry_ref": fakes.ledger.add_entry("pay2", 1, dt.date(2090, 7, 1)).as_dict(),
            "instalment_id": str(m.AdvanceInstalment.objects.first().id),
        },
    )
    assert linked.status_code == 201


def test_advance_tax_under_threshold(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    sched = get(tax_client, f"{pid(person)}/advance-tax", financial_year=FY).json()
    assert not sched["applies"] and sched["reason"] and sched["instalments"] == []
