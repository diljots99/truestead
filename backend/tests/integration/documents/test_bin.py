"""T111/T113: the bin, heavy delete, restore, purge, permanent delete; contract and isolation."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import clock as clock_module
from pfm.documents.application import bin as vault_bin
from pfm.documents.application import links, services
from pfm.documents.infrastructure.models import (
    BackupTombstone,
    Document,
    DocumentDetail,
    DocumentFilename,
    DocumentLink,
    DocumentSearch,
    DocumentText,
)
from pfm.identity.application.membership import actor_for

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


def put(client: APIClient, text: str, **extra: Any) -> str:
    r = client.post(
        "/api/v1/documents",
        {"file": SimpleUploadedFile("a.txt", text.encode()), **extra},
        format="multipart",
    )
    return str(r.json()["document"]["id"])


def entry(client: APIClient, account: Any) -> str:
    r = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "description": "Pharmacy",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(account.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"bin-key-{uuid.uuid4().hex[:12]}",
    )
    return str(r.json()["id"])


def link_to_entry(client: APIClient, doc: str, target: str) -> None:
    client.post(
        f"/api/v1/documents/{doc}/links",
        {"target_type": "journal_entry", "target_id": target, "is_evidence": True},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"bin-link-{uuid.uuid4().hex[:12]}",
    )


def reauth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pfm.documents.api.views.recently_authenticated", lambda r: True)


def test_an_unlinked_document_is_a_light_delete_and_leaves_search_and_lists(
    owner_client: APIClient,
) -> None:
    doc = put(owner_client, "findable bin words")
    assert owner_client.delete(f"/api/v1/documents/{doc}").status_code == 204
    row = Document.objects.get(id=doc)
    assert row.lifecycle == "in_bin" and row.binned_at and row.binned_by
    assert owner_client.get("/api/v1/documents").json()["results"] == []
    assert owner_client.get("/api/v1/documents", {"q": "findable"}).json()["results"] == []
    assert owner_client.get(f"/api/v1/documents/{doc}").status_code == 404
    binned = owner_client.get("/api/v1/document-bin").json()["results"]
    assert [d["id"] for d in binned] == [doc] and binned[0]["purge_after"]
    assert AuditRecord.objects.filter(action="delete", object_id=doc).exists()


def test_the_impact_preview_lists_links_flags_evidence_and_states_the_retention(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    doc = put(owner_client, "receipt text")
    link_to_entry(owner_client, doc, entry(owner_client, accounts["hdfc"]))
    impact = owner_client.get(f"/api/v1/documents/{doc}/deletion-impact").json()
    assert impact["requires_confirmation"] is True and impact["evidence_count"] == 1
    assert impact["backup_retention_days"] == 90 and len(impact["links"]) == 1
    assert impact["links"][0]["label"].endswith("Pharmacy") and impact["impact_token"]
    light = owner_client.get(f"/api/v1/documents/{put(owner_client, 'plain')}/deletion-impact")
    assert light.json()["requires_confirmation"] is False


def test_a_heavy_delete_needs_reauth_the_token_and_a_fresh_token(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = put(owner_client, "evidence doc")
    target = entry(owner_client, accounts["hdfc"])
    link_to_entry(owner_client, doc, target)
    url = f"/api/v1/documents/{doc}"
    assert owner_client.delete(url).json()["code"] == "reauthentication_required"
    reauth(monkeypatch)
    missing = owner_client.delete(url)
    assert missing.status_code == 422 and missing.json()["code"] == "confirmation_required"
    token = owner_client.get(f"{url}/deletion-impact").json()["impact_token"]
    stale = owner_client.delete(f"{url}?confirm_impact_token=old")
    assert stale.status_code == 409 and stale.json()["code"] == "impact_changed"
    assert Document.objects.get(id=doc).lifecycle == "active"
    assert owner_client.delete(f"{url}?confirm_impact_token={token}").status_code == 204
    marker = owner_client.get(f"/api/v1/records/journal_entry/{target}/documents").json()[0]
    assert marker["document"] is None and marker["link"]["state"] == "document_deleted"
    assert marker["link"]["marker"]["sha256"] == Document.objects.get(id=doc).sha256
    shown = owner_client.get(f"/api/v1/entries/{target}").json()["attachments"][0]
    assert shown["source_document_deleted"] is True and shown["marker"]["sha256"]


def test_a_member_cannot_heavy_delete(
    owner_client: APIClient, member: Any, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = member
    reauth(monkeypatch)
    doc = put(client, "member doc")
    target = entry(owner_client, accounts["icici"])
    link_to_entry(client, doc, target)
    token = client.get(f"/api/v1/documents/{doc}/deletion-impact").json()["impact_token"]
    denied = client.delete(f"/api/v1/documents/{doc}?confirm_impact_token={token}")
    assert denied.status_code == 403 and denied.json()["code"] == "owner_only"


def test_restore_brings_a_document_and_its_links_back(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    reauth(monkeypatch)
    doc = put(owner_client, "restore me")
    target = entry(owner_client, accounts["hdfc"])
    link_to_entry(owner_client, doc, target)
    token = owner_client.get(f"/api/v1/documents/{doc}/deletion-impact").json()["impact_token"]
    owner_client.delete(f"/api/v1/documents/{doc}?confirm_impact_token={token}")
    restored = owner_client.post(
        f"/api/v1/document-bin/{doc}/restore", HTTP_IDEMPOTENCY_KEY="restore-key-0001"
    )
    assert restored.status_code == 200 and restored.json()["lifecycle"] == "active"
    link = DocumentLink.objects.get(document_id=doc)
    assert link.state == "active" and link.marker_sha256 is None
    assert (
        owner_client.post(
            f"/api/v1/document-bin/{doc}/restore", HTTP_IDEMPOTENCY_KEY="restore-key-0002"
        ).status_code
        == 404
    )
    assert AuditRecord.objects.filter(action="marker_cleared").exists()


def test_restore_while_an_active_copy_exists_merges_everything(
    household: Any, accounts: dict[str, Any]
) -> None:
    owner = actor_for(household["owner"].pk)
    data = b"same bytes in both"
    old = services.upload(data, "old.txt", AUDIT).document
    target_a, target_b = uuid.uuid4(), uuid.uuid4()
    for t in (target_a, target_b):
        DocumentLink.objects.create(
            document=old, target_type="journal_entry", target_id=t, created_by="1"
        )
    newer = services.upload(b"newer version", "newer.txt", AUDIT).document
    DocumentDetail.objects.filter(document=newer).update(supersedes=old)
    token = vault_bin.deletion_impact(owner, old.id)["impact_token"]
    vault_bin.delete(owner, AUDIT, old.id, recent_reauth=True, confirm_token=token)
    twin = services.upload(data, "twin.txt", AUDIT).document
    DocumentLink.objects.create(
        document=twin, target_type="journal_entry", target_id=target_a, created_by="1"
    )
    merged = vault_bin.restore(owner, AUDIT, old.id)
    assert merged.id == twin.id
    assert DocumentLink.objects.filter(document=twin).count() == 2  # one duplicate dropped
    assert set(
        DocumentFilename.objects.filter(document=twin).values_list("filename", flat=True)
    ) == {
        "twin.txt",
        "old.txt",
    }
    assert DocumentDetail.objects.get(document=newer).supersedes_id == twin.id
    assert Document.objects.get(id=old.id).lifecycle == "purged"
    assert all(link.state == "active" for link in DocumentLink.objects.filter(document=twin))


def test_the_daily_purge_removes_everything_verifies_and_writes_a_tombstone(
    household: Any, _memory_object_store: Any
) -> None:
    owner = actor_for(household["owner"].pk)
    doc = services.upload(b"purge me words", "p.txt", AUDIT).document
    from pfm.documents.application import extraction

    extraction.extract(doc.id)
    DocumentDetail.objects.filter(document=doc).update(
        notes="private", issuer_name="X", doc_type="receipt"
    )
    key = doc.storage_key
    vault_bin.delete(owner, AUDIT, doc.id, recent_reauth=False, confirm_token=None)
    assert vault_bin.purge_due() == 0  # not due yet
    clock_module.set_clock(clock_module.FixedClock(dt.datetime.now(dt.UTC) + dt.timedelta(days=31)))
    assert vault_bin.purge_due() == 1
    row = Document.objects.get(id=doc.id)
    assert row.lifecycle == "purged" and row.storage_key is None and row.purged_at
    assert not _memory_object_store.exists(key)
    assert not DocumentText.objects.filter(document=doc).exists()
    assert not DocumentSearch.objects.filter(document=doc).exists()
    assert not DocumentFilename.objects.filter(document=doc).exists()
    kept = DocumentDetail.objects.get(document=doc)
    assert kept.doc_type == "receipt" and kept.notes == "" and kept.issuer_name is None
    assert BackupTombstone.objects.get(storage_key=key).copy_deleted_at is None
    record = AuditRecord.objects.filter(action="purge", object_id=str(doc.id)).latest("sequence")
    assert record.after["state"] == "verified"


def test_purging_bridges_the_version_chain(household: Any) -> None:
    owner = actor_for(household["owner"].pk)
    a, b, c = (services.upload(f"chain {i}".encode(), f"{i}.txt", AUDIT).document for i in range(3))
    DocumentDetail.objects.filter(document=b).update(supersedes=a)
    DocumentDetail.objects.filter(document=c).update(supersedes=b)
    vault_bin.delete(owner, AUDIT, b.id, recent_reauth=False, confirm_token=None)
    vault_bin.purge(Document.objects.get(id=b.id))
    assert DocumentDetail.objects.get(document=c).supersedes_id == a.id


def test_a_purge_of_a_document_not_in_the_bin_is_refused(household: Any) -> None:
    doc = services.upload(b"stays", "s.txt", AUDIT).document
    with pytest.raises(vault_bin.PurgeFailed):
        vault_bin.purge(doc)


def test_permanent_delete_needs_reauth_and_the_retention_acknowledgement(
    owner_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = put(owner_client, "delete me now")
    owner_client.delete(f"/api/v1/documents/{doc}")
    url = f"/api/v1/document-bin/{doc}"
    assert owner_client.delete(url).json()["code"] == "reauthentication_required"
    reauth(monkeypatch)
    no_ack = owner_client.delete(url)
    assert no_ack.status_code == 422 and no_ack.json()["code"] == "confirmation_required"
    assert owner_client.delete(f"{url}?acknowledge_backup_retention=true").status_code == 204
    assert Document.objects.get(id=doc).lifecycle == "purged"
    assert AuditRecord.objects.filter(action="permanent_delete").exists()
    assert owner_client.delete(f"{url}?acknowledge_backup_retention=true").status_code == 404


def test_a_members_bin_shows_only_their_own(owner_client: APIClient, member: Any) -> None:
    client, _ = member
    mine, theirs = put(client, "mine doc"), put(owner_client, "owner doc")
    client.delete(f"/api/v1/documents/{mine}")
    owner_client.delete(f"/api/v1/documents/{theirs}")
    assert [d["id"] for d in client.get("/api/v1/document-bin").json()["results"]] == [mine]
    assert {d["id"] for d in owner_client.get("/api/v1/document-bin").json()["results"]} == {
        mine,
        theirs,
    }
    assert (
        client.post(
            f"/api/v1/document-bin/{theirs}/restore", HTTP_IDEMPOTENCY_KEY="member-restore-1"
        ).status_code
        == 404
    )


def test_another_households_documents_are_untouchable(
    owner_client: APIClient, other_household: Any
) -> None:
    from pfm.common import tenancy

    with tenancy.tenant_context(other_household["tenant"].id):
        theirs = str(services.upload(b"theirs bin", "t.txt", AUDIT).document.id)
    assert owner_client.delete(f"/api/v1/documents/{theirs}").status_code == 404
    assert owner_client.get(f"/api/v1/documents/{theirs}/deletion-impact").status_code == 404
    assert owner_client.delete(f"/api/v1/document-bin/{theirs}").status_code in (401, 404)
    assert links.for_target("journal_entry", uuid.uuid4()) == []
