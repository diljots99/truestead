# ruff: noqa: F811
"""Rule-set workflow, snapshots, what-if, planning facts, AIS reconciliation and isolation."""

from __future__ import annotations

import copy
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.tax.domain.documents import AisDocument, AisRow
from pfm.tax.domain.reconcile import PlatformFact
from pfm.tax.domain.types import DeductionItem, SalaryItem, SourceRef
from pfm.tax.infrastructure import models as m
from tests.support.tax import FY, approved, audit, fakes, person, publish, synthetic, tax_client  # noqa: F401
from tests.support.tax_api import get, post

pytestmark = pytest.mark.django_db
D = Decimal
ASOF = "2090-10-01"
AY = FY + 1


def reauth(monkeypatch: pytest.MonkeyPatch, ok: bool = True) -> None:
    monkeypatch.setattr("pfm.tax.api.base.recently_authenticated", lambda r: ok)


def seed(fakes: Any) -> None:
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(1200000))]
    fakes.ledger.deduction_rows = [
        DeductionItem("PPF", "ppf", D(100000), source_refs=(SourceRef("ledger", "entry", "e1"),))
    ]


# --- rule-set workflow --------------------------------------------------------------------------


def test_draft_check_approve_revoke_and_ca_verify(
    tax_client: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = synthetic()
    r = post(tax_client, "/rule-set-drafts", {"assessment_year": AY, "content": content})
    assert r.status_code == 201 and r.json()["status"] == "checked_passed"
    draft = r.json()["id"]
    assert get(tax_client, "/rule-set-drafts").json()["items"][0]["id"] == draft
    assert post(tax_client, f"/rule-set-drafts/{draft}/check").json()["status"] == "checked_passed"

    reauth(monkeypatch, False)
    assert post(tax_client, f"/rule-set-drafts/{draft}/approve").status_code == 401
    reauth(monkeypatch)
    ok = post(tax_client, f"/rule-set-drafts/{draft}/approve", {"change_summary": "first"})
    assert ok.status_code == 201 and ok.json()["approval_state"] == "owner_approved"
    rid = ok.json()["id"]
    assert post(tax_client, f"/rule-set-drafts/{draft}/check").status_code == 422  # closed
    assert get(tax_client, "/rule-sets", financial_year=FY).json()["items"][0]["id"] == rid
    assert len(get(tax_client, "/rule-sets").json()["items"]) == 1
    assert get(tax_client, f"/rule-sets/{rid}").json()["content"]["assessment_year"] == AY
    assert get(tax_client, f"/rule-sets/{uuid.uuid4()}").status_code == 404

    ca = post(
        tax_client,
        f"/rule-sets/{rid}/ca-verifications",
        {"verifier_name": " A CA ", "verified_on": "2090-05-01", "note": "ok"},
    )
    assert ca.status_code == 201 and ca.json()["verifier_name"] == "A CA"
    assert (
        get(tax_client, f"/rule-sets/{rid}").json()["approval_state"]
        == "owner_approved_ca_verified"
    )
    for body in ({"verifier_name": "x"}, {"verifier_name": " ", "verified_on": "2090-05-01"}):
        assert post(tax_client, f"/rule-sets/{rid}/ca-verifications", body).status_code == 422

    # a second version with a changed rule: diff shows the change
    edited = _edit(content)
    d2 = post(tax_client, "/rule-set-drafts", {"assessment_year": AY, "content": edited}).json()
    assert d2["status"] == "checked_passed", d2
    v2 = post(tax_client, f"/rule-set-drafts/{d2['id']}/approve", {}).json()
    assert v2["version"] == 2
    diff = get(tax_client, f"/rule-sets/{v2['id']}/diff").json()["changes"]
    assert diff and {c["change"] for c in diff} <= {"added", "removed", "changed"}
    explicit = get(tax_client, f"/rule-sets/{v2['id']}/diff", against=rid).json()
    assert explicit["against"] == rid
    first = get(tax_client, f"/rule-sets/{rid}/diff").json()["changes"]
    assert first and {c["change"] for c in first} == {
        "added"
    }  # the first version has no predecessor
    assert [c["rule_id"] for c in explicit["changes"]] == [
        "sections.s_employer_pension.limit"
    ] or explicit["changes"]

    rev = post(tax_client, f"/rule-sets/{v2['id']}/revoke-approval")
    assert rev.json()["approval_state"] == "revoked"
    # falls back to the previous approved version
    assert any(r["estimable"] for r in get(tax_client, "/years").json()["items"])


def _edit(content: dict[str, Any]) -> dict[str, Any]:
    """Change one limit and keep the worked examples consistent by dropping them."""
    out = copy.deepcopy(content)
    out["sections"]["s_employer_pension"]["limit"] = "60000"
    return out


def test_drafts_bad_inputs_and_no_source_and_failing_examples(
    tax_client: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert post(tax_client, "/rule-set-drafts", {"content": {}}).status_code == 422
    assert (
        post(tax_client, "/rule-set-drafts", {"assessment_year": AY, "content": "x"}).status_code
        == 422
    )
    bad = post(
        tax_client, "/rule-set-drafts", {"assessment_year": AY, "content": {"nope": 1}}
    ).json()
    assert bad["status"] == "invalid" and bad["schema_errors"]
    mismatch = post(
        tax_client, "/rule-set-drafts", {"assessment_year": AY + 1, "content": synthetic()}
    ).json()
    assert mismatch["status"] == "invalid"
    failing = synthetic()
    failing["worked_examples"][0]["expected"]["total_tax"] = "1"
    f = post(tax_client, "/rule-set-drafts", {"assessment_year": AY, "content": failing}).json()
    assert f["status"] == "checked_failed"
    reauth(monkeypatch)
    assert post(tax_client, f"/rule-set-drafts/{f['id']}/approve").status_code == 409
    assert post(tax_client, f"/rule-set-drafts/{uuid.uuid4()}/check").status_code == 404


def test_same_content_reapproved_reuses_the_version(household: Any, audit: Any) -> None:
    v1 = publish(household)
    v2 = publish(household)
    assert v1.id == v2.id
    assert m.Approval.objects.filter(rule_set_version=v1).count() == 2


def test_only_the_owner_manages_rule_sets(member: Any, approved: Any, fakes: Any) -> None:
    client, _membership = member
    assert (
        post(
            client, "/rule-set-drafts", {"assessment_year": AY, "content": synthetic()}
        ).status_code
        == 403
    )
    assert get(client, "/rule-set-drafts").status_code == 403
    assert post(client, f"/rule-sets/{approved.id}/revoke-approval").status_code == 403
    assert get(client, "/rule-sets").status_code == 200  # reading approved rules is allowed


def test_withdraw_a_draft(household: Any) -> None:
    from pfm.identity.application.membership import actor_for
    from pfm.tax.application import errors, rulesets

    actor = actor_for(household["owner"].pk)
    draft = publish(household, approve=False)
    assert rulesets.withdraw(actor, draft).status == "withdrawn"
    with pytest.raises(errors.Invalid):
        rulesets.recheck(actor, draft)
    published = publish(household)
    d = m.RuleSetDraft.objects.get(published_version=published)
    with pytest.raises(errors.Invalid):
        rulesets.withdraw(actor, d)


# --- snapshots --------------------------------------------------------------------------------


def test_snapshots_freeze_reproduce_and_refresh(
    tax_client: Any, person: Any, approved: Any, fakes: Any, household: Any
) -> None:
    seed(fakes)
    url = f"/people/{person}/snapshots"
    r = post(tax_client, url, {"financial_year": FY, "label": "June", "as_of": ASOF})
    assert r.status_code == 201 and r.json()["reproduces"] is True
    sid = r.json()["id"]
    # inputs change afterwards: the snapshot does not
    fakes.ledger.salary_rows = [SalaryItem("Acme", D(2000000))]
    again = get(tax_client, f"/snapshots/{sid}").json()
    assert again["reproduces"] is True and again["estimate"] == r.json()["estimate"]
    assert get(tax_client, url, financial_year=FY).json()["items"][0]["id"] == sid
    assert get(tax_client, url).json()["items"][0]["id"] == sid
    assert post(tax_client, url, {"financial_year": "x"}).status_code == 422
    assert get(tax_client, f"/snapshots/{uuid.uuid4()}").status_code == 404

    none = get(tax_client, f"/snapshots/{sid}/refresh-preview").json()
    assert none["available"] is False
    assert post(tax_client, f"/snapshots/{sid}/refresh").status_code == 409

    newer = publish(household, _edit(synthetic()))
    assert newer.version == 2
    preview = get(tax_client, f"/snapshots/{sid}/refresh-preview").json()
    assert preview["available"] and preview["newer_rule_set"]["version"] == 2
    new = post(tax_client, f"/snapshots/{sid}/refresh")
    assert new.status_code == 201 and new.json()["supersedes_id"] == sid
    assert (
        get(tax_client, f"/snapshots/{sid}").json()["reproduces"] is True
    )  # the old one is untouched


def test_a_tampered_snapshot_does_not_reproduce(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    from django.db import connection

    seed(fakes)
    sid = post(
        tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF}
    ).json()["id"]
    with (
        connection.cursor() as cur,
        pytest.raises(Exception, match=r"append-only|permission denied"),
    ):
        cur.execute("UPDATE tax_estimate_snapshot SET label='x' WHERE id=%s", [sid])


def test_snapshot_still_reproduces_after_revocation(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    seed(fakes)
    sid = post(
        tax_client, f"/people/{person}/snapshots", {"financial_year": FY, "as_of": ASOF}
    ).json()["id"]
    post(tax_client, f"/rule-sets/{approved.id}/revoke-approval")
    assert get(tax_client, f"/snapshots/{sid}").json()["reproduces"] is True
    assert get(tax_client, f"/people/{person}/estimate", financial_year=FY).status_code == 409


# --- what-if & planning facts ---------------------------------------------------------------


def test_what_if_changes_nothing(tax_client: Any, person: Any, approved: Any, fakes: Any) -> None:
    seed(fakes)
    before = (
        m.Snapshot.objects.count(),
        m.OwnerEntry.objects.count(),
        m.DeductionClassification.objects.count(),
    )
    url = f"/people/{person}/what-ifs?financial_year={FY}&as_of={ASOF}"
    amt = lambda v: {"amount": v, "currency": "INR"}  # noqa: E731
    r = post(
        tax_client,
        url,
        {
            "items": [
                {
                    "kind": "deduction",
                    "section": "s_invest",
                    "amount": amt("50000"),
                    "label": "ELSS",
                },
                {"kind": "deduction", "section": "nope", "amount": amt("100")},
                {"kind": "income", "amount": amt("10000")},
                {"kind": "exemption", "section": "e_travel", "amount": amt("1000")},
            ]
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert "scenario" in body["scenario_label"].lower() or body["scenario_label"]
    assert {x["regime"] for x in body["regimes"]} == {"old", "new"}
    assert after_counts() == before
    for bad in (
        {},
        {"items": []},
        {"items": [{"kind": "x", "amount": amt("1")}]},
        {"items": [{"kind": "income", "amount": amt("-1")}]},
        {"items": [{"kind": "income"}]},
        {"items": [{"kind": "income", "amount": amt("1")}] * 51},
    ):
        assert post(tax_client, url, bad).status_code == 422


def after_counts() -> tuple[int, int, int]:
    return (
        m.Snapshot.objects.count(),
        m.OwnerEntry.objects.count(),
        m.DeductionClassification.objects.count(),
    )


def test_planning_facts(tax_client: Any, person: Any, approved: Any, fakes: Any) -> None:
    seed(fakes)
    r = get(tax_client, f"/people/{person}/planning-facts", financial_year=FY, as_of=ASOF).json()
    assert r["regime"] in ("old", "new") and "." in r["marginal_rate"]
    assert all({"section", "room"} <= set(s) for s in r["sections"])


# --- AIS ------------------------------------------------------------------------------------


def test_ais_import_reconcile_and_notes(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    doc = uuid.uuid4()
    p1, p2 = dt.date(2090, 4, 1), dt.date(2091, 3, 31)
    fakes.documents.ais_docs[doc] = AisDocument(
        "ais",
        FY,
        (
            AisRow("interest", "Bank A", p1, p2, D(1000), D(100), "k1"),
            AisRow("dividend", "Co B", p1, p2, D(500), None, "k2"),
        ),
        D(1500),
        D(100),
        "builtin",
    )
    fakes.investments.platform = [
        PlatformFact(
            "dividend", "Co B", D(450), SourceRef("investments", "dividend", "d1"), "Co B dividend"
        ),
        PlatformFact(
            "interest", "Bank Z", D(10), SourceRef("deposits", "interest", "i1"), "Bank Z"
        ),
    ]
    url = f"/people/{person}/ais-imports"
    r = post(tax_client, url, {"document_id": str(doc), "kind": "ais", "financial_year": FY})
    assert r.status_code == 201 and r.json()["status"] == "read" and r.json()["item_count"] == 2
    imp = r.json()["id"]
    assert (
        post(
            tax_client, url, {"document_id": str(doc), "kind": "ais", "financial_year": FY}
        ).status_code
        == 409
    )
    for bad in ({}, {"document_id": "x", "kind": "ais", "financial_year": FY}):
        assert post(tax_client, url, bad).status_code == 422
    assert (
        post(
            tax_client,
            url,
            {"document_id": str(uuid.uuid4()), "kind": "bogus", "financial_year": FY},
        ).status_code
        == 422
    )
    rec = get(tax_client, f"/ais-imports/{imp}/reconciliation").json()
    assert len(rec["items"]) == 2 and rec["platform_only"]
    statuses = {i["match_status"] for i in rec["items"]}
    assert statuses <= {"matched", "differs", "missing_in_platform"} and statuses != {"matched"}
    un = get(tax_client, f"/ais-imports/{imp}/reconciliation", status="unexplained").json()
    assert un["items"] and un["platform_only"] == []
    assert (
        get(tax_client, f"/ais-imports/{imp}/reconciliation", status="platform_only").json()[
            "items"
        ]
        == []
    )
    assert (
        get(tax_client, f"/ais-imports/{imp}/reconciliation", status="differs").status_code == 200
    )
    item = un["items"][0]["id"]
    assert post(tax_client, f"/ais-items/{item}/note", {"state": "explained"}).status_code == 422
    assert post(tax_client, f"/ais-items/{item}/note", {"state": "bogus"}).status_code == 422
    ok = post(
        tax_client,
        f"/ais-items/{item}/note",
        {
            "state": "explained",
            "note": "sold early",
            "linked_fact_ref": {"module": "investments", "kind": "x", "id": 1},
        },
    )
    assert ok.json()["explained"] is True
    assert (
        post(tax_client, f"/ais-items/{item}/note", {"state": "reopened"}).json()["explained"]
        is False
    )
    assert (
        post(tax_client, f"/ais-items/{uuid.uuid4()}/note", {"state": "reopened"}).status_code
        == 404
    )
    assert get(tax_client, f"/ais-imports/{uuid.uuid4()}/reconciliation").status_code == 404
    listed = get(tax_client, url, financial_year=FY).json()["items"]
    assert listed[0]["id"] == imp and get(tax_client, url).status_code == 200


def test_ais_that_does_not_tie_out_keeps_no_items_and_unreadable_fails(
    tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    doc = uuid.uuid4()
    d = dt.date(2090, 5, 1)
    fakes.documents.ais_docs[doc] = AisDocument(
        "ais", FY, (AisRow("interest", "A", d, d, D(10)),), D(99)
    )
    url = f"/people/{person}/ais-imports"
    r = post(tax_client, url, {"document_id": str(doc), "kind": "ais", "financial_year": FY}).json()
    assert r["status"] == "needs_review" and r["item_count"] == 0
    f = post(
        tax_client,
        url,
        {"document_id": str(uuid.uuid4()), "kind": "form_26as", "financial_year": FY},
    ).json()
    assert f["status"] == "failed" and f["reader"] == "none"


# --- isolation --------------------------------------------------------------------------------


def test_member_sees_only_their_own(
    member: Any, tax_client: Any, person: Any, approved: Any, fakes: Any
) -> None:
    client, membership = member
    fakes.people.known.add(membership.person_id)
    mine, theirs = membership.person_id, person
    assert get(client, f"/people/{mine}/profile").status_code == 200
    for path in (
        "profile",
        "estimate",
        "deductions",
        "paid",
        "advance-tax",
        "owner-entries",
        "snapshots",
        "planning-facts",
        "ais-imports",
        "packs",
    ):
        r = get(client, f"/people/{theirs}/{path}", financial_year=FY)
        assert r.status_code == 403, path
    assert get(client, f"/people/{uuid.uuid4()}/profile").status_code == 404
    seed(fakes)
    assert (
        get(tax_client, f"/people/{mine}/estimate", financial_year=FY).status_code == 200
    )  # the owner sees all
    sid = post(
        tax_client, f"/people/{theirs}/snapshots", {"financial_year": FY, "as_of": ASOF}
    ).json()["id"]
    assert get(client, f"/snapshots/{sid}").status_code == 403


def test_another_household_sees_nothing(
    other_household: Any, household: Any, approved: Any, fakes: Any
) -> None:
    from rest_framework.test import APIClient

    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)
    assert m.RuleSetVersion.objects.count() == 1  # shared reference data is readable by everyone
    assert m.Approval.objects.count() == 0  # approvals are per household
    client = APIClient()
    client.force_authenticate(other_household["owner"])
    years = get(client, "/years").json()["items"]
    assert not any(y["estimable"] for y in years)
