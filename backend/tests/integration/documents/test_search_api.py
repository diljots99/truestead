"""T064/T065: search ranking, filters, snippets, suggestions, retry; contract, isolation."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common import tenancy
from pfm.documents.application import extraction, search
from pfm.documents.application import services as svc
from pfm.documents.infrastructure.models import Document

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


def put(client: APIClient, text: str, name: str = "n.txt", **extra: Any) -> str:
    body = client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile(name, text.encode()), **extra},
        format="multipart",
    ).json()["document"]
    extraction.extract(__import__("uuid").UUID(body["id"]))
    return str(body["id"])


def find(client: APIClient, query: str, **params: str) -> list[dict[str, Any]]:
    response = client.get("/api/v1/documents", {"q": query, **params})
    assert response.status_code == 200, response.content
    return list(response.json()["results"])


def test_whole_word_matching_and_ranking_by_weight(owner_client: APIClient) -> None:
    body_hit = put(owner_client, "the samosa stall was busy today", "a.txt")
    tag_hit = put(owner_client, "nothing relevant here at all", "b.txt", tags=["samosa"])
    ids = [d["id"] for d in find(owner_client, "samosa")]
    assert ids == [tag_hit, body_hit]  # a tag (weight A) outranks a body word (weight D)
    assert find(owner_client, "sams") == []  # whole words only
    assert find(owner_client, "SAMOSA!") != []  # folded


def test_and_terms_and_phrases(owner_client: APIClient) -> None:
    adjacent = put(owner_client, "buy fresh green tea daily", "a.txt")
    apart = put(owner_client, "green is a colour and tea is a drink", "b.txt")
    assert {d["id"] for d in find(owner_client, "green tea")} == {adjacent, apart}
    assert [d["id"] for d in find(owner_client, '"green tea"')] == [adjacent]
    assert find(owner_client, "green violin") == []
    from pfm.documents.application.search import BadQuery

    with pytest.raises(BadQuery):
        search.parse_query("!!! ...")
    assert owner_client.get("/api/v1/documents", {"q": "..."}).status_code == 422


@pytest.mark.parametrize(
    ("text", "query"),
    [
        ("चाय और समोसा", "समोसा"),
        ("ਚਾਹ ਅਤੇ ਸਮੋਸਾ", "ਸਮੋਸਾ"),
        ("رسید چائے", "چائے"),
        ("رسید کل ١٢٠", "120"),  # digits fold across scripts
        ("رَسِيد", "رسید"),  # harakat and Yeh fold
    ],
)
def test_search_in_each_script_and_with_variants(
    owner_client: APIClient, text: str, query: str
) -> None:
    doc = put(owner_client, text)
    assert [d["id"] for d in find(owner_client, query)] == [doc]


def test_snippets_highlight_and_keep_right_to_left_text(owner_client: APIClient) -> None:
    put(owner_client, "رسید چائے اور سموسہ", "u.txt")
    result = find(owner_client, "سموسہ")[0]
    snippet = result["snippets"][0]
    text, hit = snippet["text"], snippet["ranges"][0]
    assert text[hit["start"] : hit["end"]] == "سموسہ" and snippet["page"] == 1
    assert result["snippets_withheld"] is False


def test_sensitive_snippets_are_withheld_until_reauth(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = put(owner_client, "passport number is secret", "p.txt", doc_type="identity_document")
    hit = find(owner_client, "secret")[0]
    assert hit["id"] == doc and hit["snippets"] == [] and hit["snippets_withheld"] is True
    detail = owner_client.get(f"/api/v1/documents/{doc}").json()
    assert detail["text_preview"] is None
    monkeypatch.setattr("pfm.documents.api.views.recently_authenticated", lambda r: True)
    hit = find(owner_client, "secret")[0]
    assert hit["snippets"] and hit["snippets_withheld"] is False
    assert "secret" in owner_client.get(f"/api/v1/documents/{doc}").json()["text_preview"]


def test_filters_combine_with_search_and_bin_documents_never_appear(
    owner_client: APIClient,
) -> None:
    a = put(owner_client, "premium payment", "a.txt", doc_type="premium_receipt", issuer_name="LIC")
    b = put(owner_client, "premium payment two", "b.txt")
    assert {d["id"] for d in find(owner_client, "premium")} == {a, b}
    assert [d["id"] for d in find(owner_client, "premium", doc_type="premium_receipt")] == [a]
    assert [d["id"] for d in find(owner_client, "premium", needs_details="true")] == [b]
    assert [d["id"] for d in find(owner_client, "premium", extraction_status="done")] != []
    assert find(owner_client, "premium", extraction_status="locked") == []
    Document.objects.filter(id=a).update(lifecycle="in_bin")
    assert [d["id"] for d in find(owner_client, "premium")] == [b]


def test_extraction_status_filter_counts_documents_without_a_text_row(
    owner_client: APIClient,
) -> None:
    raw = owner_client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile("a.txt", b"hello there")},
        format="multipart",
    ).json()["document"]["id"]
    pending = owner_client.get("/api/v1/documents", {"extraction_status": "pending"}).json()
    assert [d["id"] for d in pending["results"]] == [raw]


def test_a_members_results_are_limited_by_access_rules(
    owner_client: APIClient, member: Any
) -> None:
    client, _ = member
    put(owner_client, "shared keyword here", "o.txt")
    mine = put(client, "shared keyword mine", "m.txt")
    assert [d["id"] for d in find(client, "keyword")] == [mine]


def test_patch_accepts_suggestions_and_never_changes_the_file(owner_client: APIClient) -> None:
    doc = put(owner_client, "Receipt from HDFC Bank. Dated 05/03/2026", "scan.txt")
    before = Document.objects.get(id=doc).sha256
    detail = owner_client.get(f"/api/v1/documents/{doc}").json()
    fields = {s["field"] for s in detail["suggestions"]}
    assert {"doc_type", "document_date", "issuer"} <= fields
    assert detail["doc_type"] is None  # a suggestion is never a confirmed value
    patched = owner_client.patch(
        f"/api/v1/documents/{doc}",
        {
            "details_version": detail["details_version"],
            "accept_suggestions": ["doc_type", "document_date", "issuer"],
            "notes": "ok",
        },
        format="json",
    ).json()
    assert (patched["doc_type"], patched["document_date"], patched["issuer_name"]) == (
        "receipt",
        "2026-03-05",
        "HDFC Bank",
    )
    assert Document.objects.get(id=doc).sha256 == before
    assert {d["id"] for d in find(owner_client, "hdfc")} == {doc}  # details are searchable


def test_the_retry_endpoint_and_extended_detail(owner_client: APIClient) -> None:
    doc = put(owner_client, "hello world", "a.txt")
    detail = owner_client.get(f"/api/v1/documents/{doc}").json()
    assert detail["extraction"]["status"] == "done" and detail["text_preview"] == "hello world"
    retried = owner_client.post(
        f"/api/v1/documents/{doc}/extraction", HTTP_IDEMPOTENCY_KEY="retry-search-001"
    )
    assert retried.status_code == 202 and retried.json()["status"] == "pending"
    other = "00000000-0000-0000-0000-000000000000"
    assert (
        owner_client.post(
            f"/api/v1/documents/{other}/extraction", HTTP_IDEMPOTENCY_KEY="retry-search-002"
        ).status_code
        == 404
    )
    assert owner_client.get("/api/v1/documents", {"extraction_status": "bogus"}).status_code == 400


def test_another_household_never_gets_a_result_or_snippet(
    owner_client: APIClient, other_household: Any
) -> None:
    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = svc.upload(b"secret keyword theirs", "t.txt", AUDIT).document
        extraction.extract(theirs.id)
    put(owner_client, "my keyword", "m.txt")
    results = find(owner_client, "keyword")
    assert len(results) == 1 and "theirs" not in str(results)
    assert find(owner_client, "theirs") == []
