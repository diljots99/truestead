"""T123: backup, retention and the restore test, with in-memory second location and fake tools."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.audit.application.services import AuditActor
from pfm.common import clock as clock_module
from pfm.documents.application import services
from pfm.documents.infrastructure import backup
from pfm.documents.infrastructure.models import BackupRun, BackupTombstone, Document, DocumentDetail
from pfm.documents.infrastructure.storage import MemoryObjectStore

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


class FakeSnapshot:
    def __init__(self, docs: list[backup.SnapshotDocument]) -> None:
        self.docs, self.closed = docs, False

    def documents(self) -> list[backup.SnapshotDocument]:
        return self.docs

    def expected_links(self) -> int:
        return 0

    def close(self) -> None:
        self.closed = True


class FakeTools:
    """A reversible stand-in for age: the 'ciphertext' is reversed bytes, never readable."""

    def __init__(self) -> None:
        self.snapshot: FakeSnapshot | None = None
        self.public_key_only = True

    def dump_database(self) -> bytes:
        return b"PGDMP-fake-dump"

    def encrypt(self, data: bytes) -> bytes:
        return data[::-1]

    def decrypt(self, data: bytes, identity: str) -> bytes:
        assert identity == "age-private-key-file"
        return data[::-1]

    def restore_scratch(self, dump: bytes) -> backup.Snapshot:
        assert dump == b"PGDMP-fake-dump"
        assert self.snapshot is not None
        return self.snapshot


@pytest.fixture
def second() -> Any:
    remote, tools = MemoryObjectStore(), FakeTools()
    backup.set_remote(remote)
    backup.set_tools(tools)
    yield remote, tools
    backup.set_remote(None)
    backup.set_tools(None)


def snapshot_of(documents: list[Document], **override: Any) -> FakeSnapshot:
    rows = []
    for d in documents:
        values: dict[str, Any] = {
            "id": str(d.id),
            "sha256": d.sha256,
            "storage_key": d.storage_key or "",
            "created_at": d.created_at,
            "tenant_id": d.tenant_id,
            "wrapped_data_key": bytes(d.wrapped_data_key or b""),
            "has_detail": True,
            "link_count": 0,
        }
        values.update(override)
        rows.append(backup.SnapshotDocument(**values))
    return FakeSnapshot(rows)


def test_a_backup_writes_an_encrypted_dump_and_copies_only_missing_objects(
    household: Any, second: Any, _memory_object_store: Any
) -> None:
    remote, _ = second
    first = services.upload(b"first doc", "a.txt", AUDIT).document
    run = backup.run_backup()
    assert run.status == "succeeded" and run.objects_copied == 1
    name = backup.dump_name(clock_module.get_clock().now().date())
    assert remote.get(f"dumps/{name}") != b"PGDMP-fake-dump"  # never stored in the clear
    assert remote.exists(f"objects/{first.storage_key}")
    services.upload(b"second doc", "b.txt", AUDIT)
    again = backup.run_backup()
    assert again.objects_copied == 1  # only the new one
    assert remote.get(f"objects/{first.storage_key}") == _memory_object_store.get(first.storage_key)


def test_retention_deletes_old_dumps_and_tombstoned_copies(household: Any, second: Any) -> None:
    remote, _ = second
    now = clock_module.get_clock().now()
    remote.put("dumps/db-2020-01-01.dump.age", b"old")
    remote.put(f"dumps/{backup.dump_name(now.date() - dt.timedelta(days=10))}", b"recent")
    remote.put("dumps/not-a-dump.txt", b"keep")
    remote.put("objects/gone-old", b"x")
    remote.put("objects/gone-recent", b"x")
    BackupTombstone.objects.create(storage_key="gone-old", purged_at=now - dt.timedelta(days=100))
    BackupTombstone.objects.create(storage_key="gone-recent", purged_at=now - dt.timedelta(days=5))
    assert backup.run_backup().status == "succeeded"
    assert not remote.exists("dumps/db-2020-01-01.dump.age")
    assert remote.exists("dumps/not-a-dump.txt")
    assert not remote.exists("objects/gone-old") and remote.exists("objects/gone-recent")
    assert BackupTombstone.objects.get(storage_key="gone-old").copy_deleted_at is not None
    assert BackupTombstone.objects.get(storage_key="gone-recent").copy_deleted_at is None


def test_a_failing_backup_is_recorded_with_a_reason(household: Any, second: Any) -> None:
    class Broken(FakeTools):
        def dump_database(self) -> bytes:
            raise RuntimeError("pg_dump missing")

    backup.set_tools(Broken())
    run = backup.run_backup()
    assert run.status == "failed" and "backup did not complete" in (run.reason or "")
    with pytest.raises(CommandError):
        call_command("documents_backup_run")


def test_the_restore_test_verifies_every_old_enough_document(household: Any, second: Any) -> None:
    _, tools = second
    docs = [services.upload(f"doc {i}".encode(), f"{i}.txt", AUDIT).document for i in range(3)]
    backup.run_backup()
    clock_module.set_clock(
        clock_module.FixedClock(clock_module.get_clock().now() + dt.timedelta(days=5))
    )
    tools.snapshot = snapshot_of(docs)
    run = backup.restore_test("age-private-key-file")
    assert run.status == "succeeded" and run.documents_checked == 3 and run.failures == 0
    assert tools.snapshot.closed
    call_command("documents_backup_run")  # also fine through the command
    tools.snapshot = snapshot_of(docs)
    call_command("backup_restore_test", "--identity", "age-private-key-file")


def test_a_document_newer_than_24_hours_before_the_backup_is_not_checked(
    household: Any, second: Any
) -> None:
    _, tools = second
    docs = [services.upload(b"fresh doc", "f.txt", AUDIT).document]
    backup.run_backup()
    tools.snapshot = snapshot_of(docs)
    run = backup.restore_test("age-private-key-file")
    assert run.status == "succeeded" and run.documents_checked == 0


def test_a_corrupted_object_a_missing_detail_or_no_backup_fails_the_run(
    household: Any, second: Any
) -> None:
    remote, tools = second
    doc = services.upload(b"fragile doc", "f.txt", AUDIT).document
    assert backup.restore_test("x").reason  # no backup yet
    backup.run_backup()
    clock_module.set_clock(
        clock_module.FixedClock(clock_module.get_clock().now() + dt.timedelta(days=5))
    )
    tools.snapshot = snapshot_of([doc], has_detail=False)
    missing = backup.restore_test("age-private-key-file")
    assert missing.status == "failed" and missing.failures == 1
    key = f"objects/{doc.storage_key}"
    remote.put(key, remote.get(key)[:-1] + b"X")
    tools.snapshot = snapshot_of([doc])
    corrupted = backup.restore_test("age-private-key-file")
    assert corrupted.status == "failed" and "byte-for-byte" in (corrupted.reason or "")
    with pytest.raises(CommandError):
        call_command("backup_restore_test", "--identity", "age-private-key-file")
    tools.snapshot = None  # restore_scratch fails
    assert backup.restore_test("age-private-key-file").status == "failed"
    assert BackupRun.objects.filter(kind="restore_test", status="failed").count() >= 3
    assert DocumentDetail.objects.filter(document=doc).exists()
    assert uuid.UUID(str(doc.id))


def test_the_task_runs_a_backup(household: Any, second: Any) -> None:
    from pfm.documents.infrastructure.tasks import backup_run

    assert backup_run() == "succeeded"
    assert Document.objects.count() == 0
