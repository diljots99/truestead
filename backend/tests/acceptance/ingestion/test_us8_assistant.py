"""Quickstart: the owner's assistant adds a reader; saved only when every sample passes exactly."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from tests.integration.accounts.conftest import post
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
BASE = "hdfc.bank_account.pdf"
ALL = [
    "readers:read",
    "statements:read_for_review",
    "readers:validate",
    "readers:submit",
    "imports:rerun",
]


def unknown_format() -> Any:
    """A bank no built-in knows: a renamed copy of the HDFC layout."""
    st = gen.statement(BASE, last4="1234")
    return st


def household_reader() -> dict[str, Any]:
    d = copy.deepcopy(gen.definition(BASE))
    d["key"] = "home.bank.pdf"
    d["institution_code"] = None
    d["detect"]["markers"] = [{"pattern": "Statement Period", "weight": 60, "region": "first_page"}]
    return d


@pytest.fixture
def grant(owner_client: Any) -> tuple[APIClient, str, dict[str, Any]]:
    resp = (
        post(owner_client, "/assistant/grants", {"client_name": "My assistant", "scopes": ALL})
        if False
        else owner_client.post(
            "/api/v1/assistant/grants",
            {"client_name": "My assistant", "scopes": ALL},
            format="json",
        )
    )
    assert resp.status_code == 201, resp.json()
    body = resp.json()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {body['token']}")
    return client, body["token"], body


def upload_unknown(owner_client: Any, settings: Any, hdfc: Any) -> dict[str, Any]:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    from pfm.ingestion.application import readers

    # make the layout unknown by hiding the built-ins for this test
    readers._extra_builtins.clear()
    file = SimpleUploadedFile(
        "mystery.pdf", gen.render_pdf(unknown_format()), content_type="application/pdf"
    )
    return owner_client.post(
        "/api/v1/imports", {"file": file, "account_id": hdfc["id"]}, format="multipart"
    ).json()["import"]


def test_token_is_shown_once_and_hashed(grant: Any, owner_client: Any) -> None:
    _client, token, body = grant
    listed = owner_client.get("/api/v1/assistant/grants").json()
    assert token not in str(listed) and listed[0]["id"] == body["id"]
    from pfm.ingestion.infrastructure.models import AssistantGrant

    assert AssistantGrant.objects.get().token_hash != token


def test_assistant_creates_a_reader_and_the_next_statement_reads(
    owner_client: Any, hdfc: Any, settings: Any, grant: Any, monkeypatch: Any
) -> None:
    from pfm.ingestion.application import readers

    client, _t, _b = grant
    monkeypatch.setattr(readers, "builtins", lambda: [])  # nothing built in knows this bank
    created = upload_unknown(owner_client, settings, hdfc)
    assert created["state"] == "needs_review" and created["review_reasons"] == [
        "format_unrecognised"
    ]
    listed = client.get("/api/v1/assistant/review-statements").json()
    assert [r["import_id"] for r in listed] == [created["id"]]
    layout = client.get(f"/api/v1/assistant/review-statements/{created['id']}/text").json()
    text = " ".join(line["text"] for line in layout["lines"])
    assert "XXXXXXXX1234" in text and layout["redaction"] == "standard"
    definition = household_reader()
    body = {"definition": definition, "sample_import_ids": [created["id"]]}
    dry = client.post("/api/v1/assistant/readers/validate", body, format="json").json()
    assert dry["saved"] is False and dry["results"][0]["passed"] is True
    bad = copy.deepcopy(definition)
    bad["table"]["columns"][0]["x1"] = 0.01  # a date column that catches nothing
    refused = client.post(
        "/api/v1/assistant/readers/submit", {**body, "definition": bad}, format="json"
    )
    assert refused.status_code == 422
    from pfm.ingestion.infrastructure.models import Reader

    assert Reader.objects.count() == 0  # nothing saved on a failing sample
    saved = client.post("/api/v1/assistant/readers/submit", body, format="json")
    assert saved.status_code == 201 and saved.json()["current_version"] == 1
    again = client.post(f"/api/v1/assistant/imports/{created['id']}/rerun").json()
    assert again["state"] == "ready" and again["reader"] == "home.bank.pdf@1"
    # the assistant cannot post
    assert client.post(f"/api/v1/imports/{created['id']}/post").status_code in (401, 403)
    # a later fix must keep every earlier sample passing
    fixed = copy.deepcopy(definition)
    fixed["name"] = "Home bank v2"
    v2 = client.post(
        "/api/v1/assistant/readers/submit",
        {**body, "definition": fixed, "reader_id": saved.json()["id"]},
        format="json",
    )
    assert v2.status_code == 201 and v2.json()["current_version"] == 2
    activity = owner_client.get(f"/api/v1/assistant/grants/{_b['id']}/activity")
    assert activity.status_code == 200
    assert {a["tool"] for a in activity.json() if a["tool"]} >= {
        "list_review_statements",
        "submit_reader",
    }


def test_scopes_revocation_and_visibility(owner_client: Any, hdfc: Any, settings: Any) -> None:
    resp = owner_client.post(
        "/api/v1/assistant/grants",
        {"client_name": "Narrow", "scopes": ["readers:read"]},
        format="json",
    ).json()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp['token']}")
    assert client.get("/api/v1/assistant/readers").status_code == 200
    assert client.get("/api/v1/assistant/review-statements").status_code == 403
    assert client.get("/api/v1/imports").status_code in (
        401,
        403,
    )  # not the ledger, not the imports
    assert client.get("/api/v1/transactions").status_code in (401, 403)
    anon = APIClient()
    anon.credentials(HTTP_AUTHORIZATION="Bearer tsa_" + "0" * 32 + ".nope")
    assert anon.get("/api/v1/assistant/readers").status_code in (401, 403)
    assert owner_client.delete(f"/api/v1/assistant/grants/{resp['id']}").status_code == 204
    assert client.get("/api/v1/assistant/readers").status_code == 401


def test_only_statements_waiting_for_a_reader_are_visible(
    owner_client: Any, hdfc: Any, settings: Any, grant: Any
) -> None:
    client, _t, _b = grant
    settings.CELERY_TASK_ALWAYS_EAGER = True
    file = SimpleUploadedFile(
        "ok.pdf", gen.render_pdf(gen.statement(BASE)), content_type="application/pdf"
    )
    done = owner_client.post("/api/v1/imports", {"file": file}, format="multipart").json()["import"]
    assert done["state"] == "ready"
    assert client.get(f"/api/v1/assistant/review-statements/{done['id']}/text").status_code == 404
