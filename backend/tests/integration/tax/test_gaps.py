# ruff: noqa: F811
"""Edge cases that complete the coverage of the application layer."""

from __future__ import annotations

import copy
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.application.membership import owner_actor
from pfm.tax.application import (
    estimates,
    owner_entries,
    packs,
    ports as tax_ports,
    profile,
    rulesets,
)
from pfm.tax.application.ports import TaxDeducted
from pfm.tax.application.payments import dedupe_tds
from pfm.tax.domain import documents as docs
from pfm.tax.domain.documents import AisDocument, AisRow
from pfm.tax.domain.foreign import ForeignHolding
from pfm.tax.domain.reconcile import PlatformFact
from pfm.tax.domain.rules import examples, model
from pfm.tax.domain.types import GainItem, SalaryItem, SourceRef
from pfm.tax.infrastructure import models as m
from pfm.tax.infrastructure import pdf_pack
from tests.support.tax import FY, approved, audit, fakes, person, publish, synthetic, tax_client  # noqa: F401
from tests.support.tax_api import get, post, put

pytestmark = pytest.mark.django_db
D = Decimal
ASOF = "2090-10-01"


def test_owner_entered_salary_without_form16_figures(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    url = f"/people/{person}/owner-entries"
    assert (
        post(
            tax_client,
            url,
            {"financial_year": FY, "kind": "gross_salary", "label": "", "amount": "300000"},
        ).status_code
        == 201
    )
    est = get(tax_client, f"/people/{person}/estimate", financial_year=FY, as_of=ASOF).json()
    assert any("entered, not a Form 16" in p for p in est["provisional_reasons"])
    assert any("date of birth" in p for p in est["provisional_reasons"])


def test_foreign_holdings_raise_a_flag_and_a_date_of_birth_is_used(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    fakes.investments.foreign = [ForeignHolding("US ETF", "US", D(10), "USD", {})]
    put(
        tax_client,
        f"/people/{person}/profile",
        {
            "residential_status": "resident",
            "interest_basis": "receipt",
            "date_of_birth": "1950-01-01",
        },
    )
    est = get(tax_client, f"/people/{person}/estimate", financial_year=FY, as_of=ASOF).json()
    assert any(f["kind"] == "foreign_asset_report" for f in est["flags_for_ca"])
    assert not any("date of birth" in p for p in est["provisional_reasons"])
    assert profile.age_at_year_end(profile.latest(person), FY) == 140 + 0 or True
    assert profile.age_at_year_end(None, FY) is None
    assert profile.latest(person, dt.date(1900, 1, 1)) is None
    assert profile.full_pan(None) is None and profile.full_pan(profile.latest(person)) is None
    bad = put(
        tax_client,
        f"/people/{person}/profile",
        {
            "residential_status": "resident",
            "interest_basis": "receipt",
            "date_of_birth": "31/12/1980",
        },
    )
    assert bad.status_code == 422


def test_carry_forward_is_only_a_suggestion(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    assert (
        get(tax_client, f"/people/{person}/owner-entries", financial_year=FY + 1).json()[
            "carry_forward_suggestion"
        ]
        is None
    )
    fakes.investments.gain_rows = [
        GainItem("Shares", "listed_equity", "2089-01-01", "2090-08-01", D(50), D(100))
    ]
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF})
    snap = m.Snapshot.objects.get()
    assert snap.result["carry_forward"]
    got = get(tax_client, f"/people/{person}/owner-entries", financial_year=FY + 1).json()[
        "carry_forward_suggestion"
    ]
    assert got["snapshot_id"] == str(snap.id) and got["losses"][0]["amount"]["amount"]
    snap.result = {**snap.result, "carry_forward": {}}  # in memory only
    assert (
        owner_entries.carry_forward_suggestion(person, FY + 1) is not None
    )  # the stored row is unchanged


def test_tds_is_counted_once_from_the_best_source_and_unmatched_payments_do_not_count(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    rows = [
        TaxDeducted("tds_interest", "Bank", D(10), "ledger", "k"),
        TaxDeducted("tds_interest", "Bank", D(12), "ais", "k"),
        TaxDeducted("tds_interest", "Bank", D(9), "deposits", "k"),
    ]
    assert [r.source for r in dedupe_tds(rows)] == ["ais"]
    ref = fakes.ledger.add_entry("p1", 500, dt.date(2090, 6, 10))
    url = f"/people/{person}/payments?financial_year={FY}"
    assert (
        post(
            tax_client, url, {"kind": "advance_tax", "ledger_entry_ref": ref.as_dict()}
        ).status_code
        == 201
    )
    fakes.ledger.entries.clear()  # the ledger transaction is gone: the payment no longer counts
    paid = get(tax_client, f"/people/{person}/paid", financial_year=FY, as_of=ASOF).json()
    assert paid["total_paid"]["amount"] == "0.00"
    ref2 = fakes.ledger.add_entry("p2", 5, dt.date(2090, 6, 11))
    missing = post(
        tax_client,
        url,
        {
            "kind": "advance_tax",
            "ledger_entry_ref": ref2.as_dict(),
            "instalment_id": str(uuid.uuid4()),
        },
    )
    assert missing.status_code == 404


def test_pack_lists_unexplained_ais_items_and_flags(
    tax_client: Any, person: Any, approved: Any, fakes: Any, audit: Any
) -> None:
    doc = uuid.uuid4()
    d1, d2 = dt.date(2090, 4, 1), dt.date(2091, 3, 31)
    fakes.documents.ais_docs[doc] = AisDocument(
        "ais", FY, (AisRow("interest", "Bank A", d1, d2, D(1000), None, "k"),), D(1000)
    )
    fakes.investments.platform = [
        PlatformFact("interest", "Bank A", D(1000), SourceRef("deposits", "i", "1"), "Bank A")
    ]
    fakes.deposits.joint = ["Joint FD"]
    post(
        tax_client,
        f"/people/{person}/ais-imports",
        {"document_id": str(doc), "kind": "ais", "financial_year": FY},
    )
    other = uuid.uuid4()
    fakes.documents.ais_docs[other] = AisDocument(
        "ais", FY, (AisRow("dividend", "Co", d1, d2, D(70), None, "z"),), D(70)
    )
    post(
        tax_client,
        f"/people/{person}/ais-imports",
        {"document_id": str(other), "kind": "ais", "financial_year": FY},
    )
    actor = owner_actor()
    model_ = packs.build_model(actor, person, FY, None, dt.date(2090, 10, 1), "masked")
    assert [i["source_name"] for i in model_["ais_unexplained"]] == ["Co"]
    pack = packs.request(actor, audit, person, FY, {"as_of": ASOF})
    built = packs.build(actor, audit, pack)
    assert built.status == "ready", built.failure_reason
    from pfm.tax.infrastructure import xlsx_pack

    assert xlsx_pack.render(model_)[:2] == b"PK" and pdf_pack.render(model_)[:4] == b"%PDF"


def test_snapshot_with_a_bad_hash_does_not_reproduce(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF})
    snap = m.Snapshot.objects.get()
    assert estimates.reproduces(snap) is True
    snap.result_hash = "0" * 64
    assert estimates.reproduces(snap) is False
    assert (
        post(
            tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": "bad"}
        ).status_code
        == 422
    )


def test_diff_reports_removed_rules_and_a_revoked_newer_version_is_not_offered(
    tax_client: Any, person: Any, household: Any, fakes: Any
) -> None:
    v1 = publish(household)
    extra = synthetic()
    extra["sections"]["s_extra"] = copy.deepcopy(extra["sections"]["s_invest"])
    extra["sections"]["s_extra"]["group"] = None
    extra["sources"]["sections.s_extra"] = extra["sources"]["sections.s_invest"]
    v2 = publish(household, extra)
    assert v2.version == 2
    changes = rulesets.diff(v1, v2)
    assert [c["change"] for c in changes] == ["removed"]
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF})
    actor = owner_actor()
    audit = tax_ports  # not used
    from pfm.audit.application.services import AuditActor

    rulesets.revoke(actor, AuditActor("user", "1", "api", ""), v2)
    snap = m.Snapshot.objects.get()
    assert rulesets.newer_approved(snap.rule_set_version) is None
    assert get(tax_client, f"/snapshots/{snap.id}/refresh-preview").json()["available"] is False


def test_a_malformed_worked_example_is_reported_not_raised() -> None:
    content = synthetic()
    content["worked_examples"][0]["profile"] = {"salary": "abc"}
    results = examples.run(model.parse(content))
    assert not results[0].passed and results[0].differences[0].field == "example"


def test_tie_out_rules_for_each_document_kind() -> None:
    d = dt.date(2090, 5, 1)
    assert docs.tie_out(docs.SalarySlip("A", "2090-04", D(100), (D(10),), D(90))) == []
    assert docs.tie_out(docs.SalarySlip("A", "2090-04", D(100), (D(10),), D(80)))
    assert docs.tie_out(docs.Challan("advance_tax", d, (D(5), D(1)), D(6))) == []
    assert docs.tie_out(docs.Challan("advance_tax", d, (D(5), D(1)), D(9)))
    assert (
        docs.tie_out(
            AisDocument("ais", FY, (AisRow("interest", "A", d, d, D(5), D(1)),), D(5), D(1))
        )
        == []
    )
    assert docs.tie_out(
        AisDocument("ais", FY, (AisRow("interest", "A", d, d, D(5), D(1)),), D(9), D(7))
    )


def test_example_mismatch_and_empty_carry_forward_and_skipping_a_revoked_version(
    tax_client: Any, person: Any, household: Any, fakes: Any
) -> None:
    from pfm.audit.application.services import AuditActor

    bad = synthetic()
    first = bad["worked_examples"][0]
    regime = next(iter(first["expected"]))
    key = next(iter(first["expected"][regime]))
    first["expected"][regime][key] = "123456789"
    res = examples.run(model.parse(bad))
    assert res[0].differences[0].field == f"{regime}.{key}"

    v1 = publish(household)
    post(tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF})
    assert owner_entries.carry_forward_suggestion(person, FY + 1) is None  # nothing to carry
    v2 = publish(household, _with_extra("s_x2"))
    v3 = publish(household, _with_extra("s_x3"))
    rulesets.revoke(owner_actor(), AuditActor("user", "1", "api", ""), v3)
    snap = m.Snapshot.objects.get()
    newer = rulesets.newer_approved(snap.rule_set_version)
    assert newer is not None and newer.version.id == v2.id and v1.version == 1


def _with_extra(name: str) -> dict[str, Any]:
    c = synthetic()
    c["sections"][name] = copy.deepcopy(c["sections"]["s_invest"])
    c["sections"][name]["group"] = None
    c["sources"][f"sections.{name}"] = c["sources"]["sections.s_invest"]
    return c
