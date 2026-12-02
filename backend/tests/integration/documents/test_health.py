"""T126/T129: vault health, alerts and the backup scenario end to end (quickstart Scenario 8)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.common import clock as clock_module
from pfm.documents.application import extraction, health
from pfm.documents.infrastructure import backup
from pfm.documents.infrastructure.models import BackupRun, Document
from pfm.documents.infrastructure.storage import MemoryObjectStore
from tests.integration.documents.test_backup import FakeTools, snapshot_of

pytestmark = pytest.mark.django_db


def put(client: APIClient, data: bytes, name: str = "a.txt", **extra: Any) -> str:
    r = client.post(
        "/api/v1/documents", {"file": SimpleUploadedFile(name, data), **extra}, format="multipart"
    )
    return str(r.json()["document"]["id"])


def codes(body: dict[str, Any]) -> set[str]:
    return {a["code"] for a in body["alerts"]}


def test_counts_extraction_statuses_and_a_first_run_with_no_backup(
    owner_client: APIClient, f09: dict[str, bytes]
) -> None:
    import uuid

    done = put(owner_client, b"readable words")
    extraction.extract(uuid.UUID(done))
    put(owner_client, f09["locked.pdf"], "l.pdf")
    put(owner_client, b"never extracted yet", "p.txt", doc_type="receipt")
    body = owner_client.get("/api/v1/document-vault/health").json()
    assert (body["documents"], body["locked"], body["needs_details"]) == (3, 1, 2)
    assert body["extraction"] == {"done": 1, "pending": 1, "locked": 1}
    assert body["last_backup"] is None and codes(body) == {"backup_stale"}
    assert body["integrity"]["failures"] == 0


def test_a_fresh_backup_clears_the_banner_and_failures_raise_it(
    owner_client: APIClient, member: Any, _memory_object_store: Any
) -> None:
    client, _ = member
    assert client.get("/api/v1/document-vault/health").status_code == 403
    backup.set_remote(MemoryObjectStore())
    backup.set_tools(FakeTools())
    try:
        put(owner_client, b"backed up")
        backup.run_backup()
        assert codes(owner_client.get("/api/v1/document-vault/health").json()) == set()
        now = clock_module.get_clock().now()
        clock_module.set_clock(clock_module.FixedClock(now + dt.timedelta(hours=40)))
        assert codes(health.health()) == {"backup_stale"}
        BackupRun.objects.create(
            kind="backup", status="failed", started_at=now + dt.timedelta(hours=40), reason="x"
        )
        BackupRun.objects.create(
            kind="restore_test",
            status="failed",
            started_at=now + dt.timedelta(hours=40),
            reason="y",
        )
        Document.objects.update(fixity_ok=False)
        assert codes(health.health()) == {
            "backup_stale",
            "backup_failed",
            "restore_test_failed",
            "integrity_failure",
        }
    finally:
        backup.set_remote(None)
        backup.set_tools(None)


def test_scenario_8_backup_then_restore_test_is_byte_identical(
    household: Any, _memory_object_store: Any
) -> None:
    from pfm.audit.application.services import AuditActor
    from pfm.documents.application import services

    tools = FakeTools()
    backup.set_remote(MemoryObjectStore())
    backup.set_tools(tools)
    try:
        docs = [
            services.upload(
                f"scenario {i}".encode(), f"{i}.txt", AuditActor("user", "1", "api", "")
            ).document
            for i in range(5)
        ]
        assert backup.run_backup().status == "succeeded"
        clock_module.set_clock(
            clock_module.FixedClock(clock_module.get_clock().now() + dt.timedelta(days=5))
        )
        tools.snapshot = snapshot_of(docs)
        run = backup.restore_test("age-private-key-file")
        assert (run.status, run.documents_checked, run.failures) == ("succeeded", 5, 0)
        assert codes(health.health()) == {"backup_stale"}  # time moved on five days
    finally:
        backup.set_remote(None)
        backup.set_tools(None)
