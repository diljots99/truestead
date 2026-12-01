"""T045: the statement endpoints match contracts/openapi.yaml; creating POSTs need a key."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from tests.contract.test_accounts_us1 import properties
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


@pytest.fixture
def statement(register: Any, owner_client: APIClient) -> dict[str, Any]:
    account = register(opening_balance=inr("100.00")).json()
    created = post(
        owner_client,
        "/statements",
        {
            "account_id": account["id"],
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "opening_balance": inr("100.00"),
            "closing_balance": inr("100.00"),
        },
    )
    assert created.status_code == 201, created.json()
    return {**created.json(), "ledger": account["ledger_account_id"]}


def test_statement_shapes_match_the_contract(
    statement: dict[str, Any], owner_client: APIClient
) -> None:
    assert set(statement) - {"ledger"} == properties("Statement")
    detail = owner_client.get(f"/api/v1/statements/{statement['id']}").json()
    assert set(detail) == properties("StatementDetail")
    assert set(detail["summary"]) == properties("ReconciliationSummary")
    assert set(owner_client.get("/api/v1/statements").json()) == {"next_cursor", "results"}


def test_lines_marks_and_summaries_match_the_contract(
    statement: dict[str, Any], owner_client: APIClient
) -> None:
    post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-10-05",
            "description": "x",
            "amount": inr("1.00"),
            "from_account_id": statement["ledger"],
        },
    )
    page = owner_client.get(f"/api/v1/statements/{statement['id']}/lines").json()
    assert set(page) == {"next_cursor", "results"} and set(page["results"][0]) == properties(
        "ReconcileLine"
    )
    marks = post(
        owner_client,
        f"/statements/{statement['id']}/cleared-marks",
        {"items": [{"journal_line_id": page["results"][0]["journal_line_id"], "mark": "cleared"}]},
    )
    assert set(marks.json()) == properties("ReconciliationSummary") - set()


def test_reconcile_refusal_carries_the_summary_and_creating_posts_need_a_key(
    statement: dict[str, Any], owner_client: APIClient
) -> None:
    post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-10-05",
            "description": "x",
            "amount": inr("1.00"),
            "from_account_id": statement["ledger"],
        },
    )
    refused = post(owner_client, f"/statements/{statement['id']}/reconcile")
    assert refused.status_code == 409 and set(refused.json()["summary"]) == properties(
        "ReconciliationSummary"
    )
    sid = statement["id"]
    for method, url, body in (
        ("post", "/api/v1/statements", {}),
        ("post", f"/api/v1/statements/{sid}/reconcile", {}),
        ("post", f"/api/v1/statements/{sid}/missing-entry", {}),
    ):
        assert getattr(owner_client, method)(url, body, format="json").status_code == 400, url
    assert (
        owner_client.post(
            f"/api/v1/statements/{sid}/document",
            {"file": SimpleUploadedFile("a.pdf", b"%PDF-1")},
            format="multipart",
        ).status_code
        == 400
    )


def test_reconcile_is_idempotent_with_a_key_and_posts_nothing_twice(
    statement: dict[str, Any], owner_client: APIClient
) -> None:
    key = "recon-same-key-0000001"

    def send() -> Any:
        return owner_client.post(
            f"/api/v1/statements/{statement['id']}/reconcile",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY=key,
        )

    first, second = send(), send()
    assert first.status_code == second.status_code == 200 and first.json() == second.json()
    assert len([e for e in first.json()["events"] if e["action"] == "reconciled"]) == 1
