"""T059: quickstart Scenario 2: link documents to the records they prove, both directions."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.audit.infrastructure.models import AuditRecord

pytestmark = pytest.mark.django_db


def test_scenario_2_links_in_both_directions_and_unlink_is_audited(
    owner_client: Any, accounts: dict[str, Any]
) -> None:
    def upload(data: bytes) -> str:
        r = owner_client.post(
            "/api/v1/documents", {"file": SimpleUploadedFile("a.pdf", data)}, format="multipart"
        )
        return str(r.json()["document"]["id"])

    entry = owner_client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(accounts["hdfc"].id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="acc-us2-key-00000001",
    ).json()["id"]
    first, second = upload(b"%PDF-1.7\nfirst"), upload(b"%PDF-1.7\nsecond")
    n = iter(range(2, 10))

    def link(doc: str, kind: str, target: str, **extra: Any) -> dict[str, Any]:
        return owner_client.post(  # type: ignore[no-any-return]
            f"/api/v1/documents/{doc}/links",
            {"target_type": kind, "target_id": target, **extra},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"acc-us2-key-{next(n):08d}",
        ).json()

    to_entry = link(first, "journal_entry", entry, locator={"page": 1})
    link(first, "ledger_account", str(accounts["hdfc"].id))
    link(second, "journal_entry", entry)
    both = owner_client.get(f"/api/v1/records/journal_entry/{entry}/documents").json()
    assert {r["document"]["id"] for r in both} == {first, second}
    from_document = owner_client.get(f"/api/v1/documents/{first}/links").json()
    assert {r["target_type"] for r in from_document} == {"journal_entry", "ledger_account"}
    assert owner_client.delete(f"/api/v1/document-links/{to_entry['id']}").status_code == 204
    assert AuditRecord.objects.filter(action="unlink", object_id=first).count() == 1
    remaining = owner_client.get(f"/api/v1/records/journal_entry/{entry}/documents").json()
    assert [r["document"]["id"] for r in remaining] == [second]
