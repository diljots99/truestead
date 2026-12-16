"""Every loans endpoint through the API, plus cross-household isolation (T029, T114)."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db
_keys = count(1)


def call(client: APIClient, method: str, url: str, body: dict[str, Any] | None = None) -> Any:
    kwargs: dict[str, Any] = {"format": "json"}
    if method in ("post", "put", "patch"):
        kwargs["HTTP_IDEMPOTENCY_KEY"] = f"loan-key-{next(_keys):012d}"
        return getattr(client, method)(f"/api/v1{url}", body or {}, **kwargs)
    return client.get(f"/api/v1{url}", body or {})


def new_loan(
    client: APIClient, folks: dict[str, Any], bank: dict[str, Any], **extra: Any
) -> dict[str, Any]:
    body = {
        "kind": "personal",
        "nickname": "Sample personal loan",
        "open_date": "2026-04-01",
        "start_date": "2026-04-01",
        "holders": [{"person_id": str(folks["owner"]), "legal_pct": "100"}],
        "lender_institution_code": "HDFC",
        "last4": "9876",
        "sanctioned_amount": {"amount": "2400000.00"},
        "emi_day": 5,
        "repaying_financial_account_id": bank["id"],
        "terms": {"fixed_rate": "12", "emi_amount": "32500.00", "tenure_months": 96},
        "opening_outstanding": "2295000.00",
        "opening_date": "2026-04-01",
        "prepayment_charge_rule": {"percent": "2"},
    }
    body.update(extra)
    body["account_number"] = f"12345678{body['last4']}"
    response = call(client, "post", "/loans", body)
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def test_api_walkthrough(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    loan = new_loan(owner_client, folks, bank)
    lid = f"/loans/{loan['id']}"
    assert loan["outstanding"]["amount"] == "2295000.00" and loan["outstanding_status"] == "Derived"
    assert "123456789876" not in str(loan) and loan["last4"] == "9876"
    assert call(owner_client, "get", "/loans").json()["results"][0]["id"] == loan["id"]
    assert (
        call(owner_client, "get", "/loans/totals").json()["total_outstanding"]["amount"]
        == "2295000.00"
    )
    future = call(owner_client, "get", "/loans/totals", {"as_of": "2027-03-31"}).json()
    assert future["label"] == "Projection"
    assert call(owner_client, "get", lid).status_code == 200
    assert (
        call(
            owner_client,
            "patch",
            lid,
            {
                "purpose": "business",
                "start_date": "2026-04-01",
                "sanctioned_amount": "2500000",
                "repaying_financial_account_id": bank["id"],
            },
        ).json()["purpose"]
        == "business"
    )
    rep = call(
        owner_client,
        "post",
        f"{lid}/repayments",
        {
            "paid_on": "2026-05-05",
            "amount": "32500.00",
            "from_financial_account_id": bank["id"],
            "charges": [{"kind": "late_fee", "amount": "0"}],
        },
    )
    assert rep.status_code == 201 and rep.json()["principal"]["amount"] == "9550.00"
    assert (
        call(owner_client, "get", f"{lid}/repayments").json()["results"][0]["split_status"]
        == "Derived"
    )
    fixed = call(
        owner_client,
        "post",
        f"{lid}/repayments/{rep.json()['id']}/correct-split",
        {"principal": "9500", "interest": "23000"},
    )
    assert fixed.status_code == 201
    assert (
        call(
            owner_client,
            "post",
            f"{lid}/repayments/{loan['id']}/correct-split",
            {"principal": "1", "interest": "1"},
        ).status_code
        == 404
    )
    assert call(owner_client, "get", f"{lid}/expected-emis").status_code == 200
    assert (
        call(
            owner_client,
            "post",
            f"{lid}/charges",
            {
                "kind": "bounce",
                "charged_on": "2026-06-05",
                "amount": "500",
                "tax_amount": "90",
                "from_financial_account_id": bank["id"],
            },
        ).status_code
        == 201
    )
    assert "bounce" in call(owner_client, "get", f"{lid}/charges").json()["cost_summary"]
    assert (
        call(
            owner_client,
            "post",
            f"{lid}/terms",
            {
                "effective_from": "2026-09-01",
                "fixed_rate": "13",
                "tenure_months": 80,
                "change_kind": "rate_changed_tenure_kept",
            },
        ).status_code
        == 201
    )
    assert len(call(owner_client, "get", f"{lid}/terms").json()["results"]) == 2
    assert call(owner_client, "get", f"{lid}/schedule").json()["projection_available"]
    pp = call(
        owner_client,
        "post",
        "/calculators/part-payment",
        {"loan_id": loan["id"], "amount": "200000", "on": "2026-11-30"},
    ).json()
    assert pp["label"] == "Projection" and len(pp["options"]) == 2
    fc = call(
        owner_client,
        "post",
        "/calculators/foreclosure",
        {"loan_id": loan["id"], "on": "2026-11-30"},
    ).json()
    assert fc["label"].startswith("Estimate")
    assert (
        call(
            owner_client,
            "post",
            "/calculators/part-payment",
            {"loan_id": loan["id"], "amount": "x"},
        ).status_code
        == 422
    )
    assert (
        call(owner_client, "get", f"{lid}/tax-summary", {"fy": "2026-27"}).json()["interest_paid"][
            "amount"
        ]
        == "23000.00"
    )
    assert call(
        owner_client,
        "post",
        f"{lid}/interest-certificates",
        {"financial_year": "2026-27", "interest_amount": "24000"},
    ).json()["flagged"]
    assert call(owner_client, "get", f"{lid}/history").json()["results"] == []
    soa_body = {
        "period_start": "2026-04-01",
        "period_end": "2026-05-31",
        "opening_principal": "2295000",
        "closing_principal": "2285500",
        "rows": [
            {
                "row_no": 1,
                "row_date": "2026-05-05",
                "kind": "emi",
                "principal": "9500",
                "interest": "23000",
                "total": "32500",
            }
        ],
    }
    bad = dict(soa_body, closing_principal="1")
    assert call(owner_client, "post", f"{lid}/soas", bad).status_code == 422
    soa = call(owner_client, "post", f"{lid}/soas", soa_body)
    assert soa.status_code == 201
    sid = soa.json()["id"]
    assert call(owner_client, "get", f"{lid}/soas").json()["results"][0]["id"] == sid
    assert call(owner_client, "get", f"/soas/{sid}").status_code == 200
    proposed = call(owner_client, "post", f"/soas/{sid}/matches/propose").json()["results"]
    confirmed = call(
        owner_client,
        "post",
        f"/soas/{sid}/matches/confirm",
        {"match_ids": [proposed[0]["id"]]},
    ).json()
    assert confirmed["reconciled"] is True
    assert (
        call(
            owner_client, "post", f"/soas/{sid}/matches/confirm", {"match_ids": [loan["id"]]}
        ).status_code
        == 404
    )
    assert (
        call(
            owner_client, "post", f"/soas/{sid}/rows/{loan['id']}/resolve", {"how": "rejected"}
        ).status_code
        == 404
    )
    row_id = call(owner_client, "get", f"/soas/{sid}").json()["rows"][0]["id"]
    assert (
        call(
            owner_client, "post", f"/soas/{sid}/rows/{row_id}/resolve", {"how": "rejected"}
        ).status_code
        == 200
    )
    assert call(owner_client, "get", f"/soas/{loan['id']}").status_code == 404
    assert call(owner_client, "get", "/loan-settings").json()["soa_match_window_days"] == 3
    assert (
        call(owner_client, "put", "/loan-settings", {"soa_match_window_days": 4}).json()[
            "soa_match_window_days"
        ]
        == 4
    )
    assert (
        call(owner_client, "post", f"{lid}/reveal-number").json()["loan_number"] == "123456789876"
    )
    assert call(owner_client, "post", f"{lid}/close").status_code == 409
    assert call(owner_client, "post", f"{lid}/reopen", {"reason": "x"}).status_code == 409
    assert (
        call(
            owner_client,
            "post",
            f"{lid}/disbursals",
            {
                "disbursal_date": "2026-05-06",
                "amount": "10",
                "recipient_kind": "own_account",
                "recipient_financial_account_id": bank["id"],
            },
        ).status_code
        == 201
    )


def test_api_gold_private_refinance(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    gold = new_loan(
        owner_client,
        folks,
        bank,
        kind="gold",
        nickname="Gold",
        last4="1010",
        repayment_pattern="interest_only_bullet",
        emi_day=None,
        repaying_financial_account_id=None,
        terms={"fixed_rate": "9"},
        opening_outstanding="150000",
    )
    gid = f"/loans/{gold['id']}"
    pledge = call(
        owner_client,
        "post",
        f"{gid}/pledges",
        {"description": "Chain", "weight_grams": "40", "pledged_on": "2026-04-01", "karat": 22},
    )
    assert pledge.status_code == 201
    assert call(owner_client, "get", f"{gid}/pledges").json()["results"][0]["state"] == "active"
    ltv = call(owner_client, "get", f"{gid}/ltv").json()
    assert ltv["status"] == "Unknown" and ltv["reason"]
    pid = pledge.json()["id"]
    assert (
        call(
            owner_client,
            "post",
            f"{gid}/pledges/{gold['id']}/release",
            {"released_on": "2026-06-01"},
        ).status_code
        == 404
    )
    assert (
        call(
            owner_client, "post", f"{gid}/pledges/{pid}/release", {"released_on": "2026-06-01"}
        ).json()["state"]
        == "released"
    )
    friend = new_loan(
        owner_client,
        folks,
        bank,
        kind="private_given",
        nickname="To Ravi",
        lender_institution_code=None,
        lender_person_id=str(folks["friend"]),
        last4="2020",
        repayment_pattern="no_fixed_schedule",
        emi_day=None,
        repaying_financial_account_id=None,
        terms=None,
        opening_outstanding="50000",
    )
    fid = f"/loans/{friend['id']}"
    assert (
        call(
            owner_client,
            "put",
            f"{fid}/private-terms",
            {
                "interest_rate": "12",
                "interest_kind": "simple",
                "target_date": "2027-05-01",
                "commitment_kind": "target_date",
            },
        ).status_code
        == 200
    )
    assert call(owner_client, "get", f"{fid}/private-terms").json()["interest_kind"] == "simple"
    assert call(owner_client, "get", f"{fid}/commitment-guidance").json()["label"] == "Suggestion"
    assert call(owner_client, "get", f"{fid}/interest-due").json()["status"] in (
        "Derived",
        "Unknown",
    )
    assert call(owner_client, "get", f"{gid}/private-terms").json()["interest_kind"] is None
    old = new_loan(
        owner_client,
        folks,
        bank,
        nickname="Old",
        last4="3030",
        opening_outstanding="120000",
        terms={"fixed_rate": "14", "emi_amount": "12000"},
    )
    result = call(
        owner_client,
        "post",
        f"/loans/{old['id']}/refinance",
        {
            "on": "2026-11-30",
            "topup": "80000",
            "fees": "1000",
            "account_id": bank["id"],
            "new_loan": {
                "kind": "personal",
                "nickname": "New",
                "lender_institution_code": "HDFC",
                "terms": {"fixed_rate": "11", "emi_amount": "9000"},
            },
        },
    )
    assert result.status_code == 201, result.json()
    assert (
        call(owner_client, "get", f"/loans/{old['id']}/history").json()["results"][0]["kind"]
        == "refinance"
    )
    assert (
        call(owner_client, "get", f"/loans/{result.json()['new_loan_id']}").json()["outstanding"][
            "amount"
        ]
        == "200000.00"
    )


def test_api_isolation_and_validation(
    owner_client: APIClient,
    folks: dict[str, Any],
    bank: dict[str, Any],
    other_household: Any,
    household: Any,
) -> None:
    loan = new_loan(owner_client, folks, bank)
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)
    lid = f"/loans/{loan['id']}"
    for method, path in (
        ("get", lid),
        ("get", f"{lid}/repayments"),
        ("get", f"{lid}/schedule"),
        ("get", f"{lid}/terms"),
        ("get", f"{lid}/soas"),
        ("get", f"{lid}/ltv"),
        ("get", f"{lid}/history"),
        ("get", f"{lid}/expected-emis"),
        ("get", f"{lid}/charges"),
        ("get", f"{lid}/pledges"),
        ("get", f"{lid}/tax-summary"),
        ("post", f"{lid}/close"),
        ("post", f"{lid}/reveal-number"),
        ("post", f"{lid}/repayments"),
    ):
        assert call(stranger, method, path).status_code in (403, 404), path
    assert call(stranger, "get", "/loans").json()["results"] == []
    tenancy.activate_tenant(household["tenant"].id)
    anonymous = APIClient()
    assert anonymous.get("/api/v1/loans").status_code in (401, 403)
    assert call(owner_client, "post", "/loans", {"kind": "personal"}).status_code == 422
    assert call(owner_client, "post", "/loans", {}).status_code == 422
    assert call(owner_client, "get", f"/loans/{loan['id']}", {"as_of": "bad"}).status_code == 422
    assert (
        call(owner_client, "get", "/loans/00000000-0000-0000-0000-000000000000").status_code == 404
    )
