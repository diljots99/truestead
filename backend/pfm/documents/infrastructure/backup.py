"""Encrypted off-site backup, retention and the restore test (research R17, SC-011).

The server holds only the `age` PUBLIC key, so a stolen server cannot read or alter past backups.
Storage objects are already envelope-encrypted and are copied as they are; the database dump is
encrypted before it leaves the server. The restore test needs the offline `age` private key and
`DOCUMENT_MASTER_KEY`, supplied only for the run.

External tools (`pg_dump`, `age`, `pg_restore`) sit behind the `BackupTools` port; the real
implementation shells out and is exercised in the worker image, the tests use a fake.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import subprocess
import uuid
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings

from pfm.common.clock import get_clock
from pfm.documents.domain import retention
from pfm.documents.infrastructure.models import BackupRun, BackupTombstone
from pfm.documents.infrastructure.storage import (
    MemoryObjectStore,
    ObjectStore,
    S3ObjectStore,
    get_store,
)

DUMP_PATTERN = re.compile(r"^db-(\d{4}-\d{2}-\d{2})\.dump\.age$")


@dataclass(frozen=True)
class SnapshotDocument:
    """What the restored database says about one document."""

    id: str
    sha256: str
    storage_key: str
    created_at: dt.datetime
    tenant_id: uuid.UUID
    wrapped_data_key: bytes
    has_detail: bool
    link_count: int


class Snapshot(Protocol):
    def documents(self) -> list[SnapshotDocument]: ...
    def expected_links(self) -> int: ...
    def close(self) -> None: ...


class BackupTools(Protocol):
    def dump_database(self) -> bytes: ...
    def encrypt(self, data: bytes) -> bytes: ...
    def decrypt(self, data: bytes, identity: str) -> bytes: ...
    def restore_scratch(self, dump: bytes) -> Snapshot: ...


class ShellTools:  # pragma: no cover - needs pg_dump, age and pg_restore (worker image)
    def _run(self, args: list[str], data: bytes | None = None) -> bytes:
        done = subprocess.run(args, input=data, capture_output=True, check=True, timeout=3600)  # noqa: S603
        return done.stdout

    def dump_database(self) -> bytes:
        return self._run(["pg_dump", "-Fc", str(settings.DATABASES["default"]["NAME"])])

    def encrypt(self, data: bytes) -> bytes:
        return self._run(["age", "-r", settings.BACKUP_AGE_RECIPIENT], data)

    def decrypt(self, data: bytes, identity: str) -> bytes:
        return self._run(["age", "-d", "-i", identity], data)

    def restore_scratch(self, dump: bytes) -> Snapshot:
        raise NotImplementedError("Run the restore test through the operations runbook.")


_remote: ObjectStore | None = None
_tools: BackupTools | None = None


def get_remote() -> ObjectStore:
    global _remote
    if _remote is None:
        _remote = S3ObjectStore.for_backup() if settings.BACKUP_S3_BUCKET else MemoryObjectStore()
    return _remote


def set_remote(store: ObjectStore | None) -> None:
    global _remote
    _remote = store


def get_tools() -> BackupTools:
    global _tools
    if _tools is None:
        _tools = ShellTools()
    return _tools


def set_tools(tools: BackupTools | None) -> None:
    global _tools
    _tools = tools


def dump_name(day: dt.date) -> str:
    return f"db-{day.isoformat()}.dump.age"


def run_backup() -> BackupRun:
    """Dump and encrypt the database, copy missing objects, apply the 90-day retention."""
    now = get_clock().now()
    run = BackupRun.objects.create(kind="backup", status="running", started_at=now)
    try:
        remote, local = get_remote(), get_store()
        name = dump_name(now.date())
        remote.put(f"dumps/{name}", get_tools().encrypt(get_tools().dump_database()))
        have = {key for key, _ in remote.list_objects()}
        copied = 0
        for key, _ in local.list_objects():
            if f"objects/{key}" not in have:
                remote.put(f"objects/{key}", local.get(key))  # write-once: copy what is missing
                copied += 1
        _apply_retention(remote, now)
        run.status, run.objects_copied, run.db_dump_name = "succeeded", copied, name
    except Exception as exc:
        run.status, run.reason = "failed", f"{type(exc).__name__}: backup did not complete"
    run.finished_at = get_clock().now()
    run.save()
    return run


def _apply_retention(remote: ObjectStore, now: dt.datetime) -> None:
    days = settings.BACKUP_RETENTION_DAYS
    for key, _ in remote.list_objects():
        match = DUMP_PATTERN.match(key.removeprefix("dumps/"))
        if key.startswith("dumps/") and match:
            day = dt.date.fromisoformat(match.group(1))
            if retention.dump_expired(day, now.date(), days):
                remote.delete(key)
    for tombstone in BackupTombstone.objects.filter(copy_deleted_at__isnull=True):
        if retention.backup_copy_due(tombstone.purged_at, now, days):
            remote.delete(f"objects/{tombstone.storage_key}")
            tombstone.copy_deleted_at = now
            tombstone.save()


def latest_dump_name() -> str | None:
    names = sorted(
        k.removeprefix("dumps/") for k, _ in get_remote().list_objects() if k.startswith("dumps/")
    )
    return names[-1] if names else None


def restore_test(identity: str) -> BackupRun:
    """Restore the latest dump into a scratch database and verify every old-enough document."""
    started = get_clock().now()
    run = BackupRun.objects.create(kind="restore_test", status="running", started_at=started)
    snapshot: Snapshot | None = None
    try:
        name = latest_dump_name()
        if name is None:
            raise LookupError("no backup to restore")
        tools = get_tools()
        dump = tools.decrypt(get_remote().get(f"dumps/{name}"), identity)
        snapshot = tools.restore_scratch(dump)
        cutoff = started - dt.timedelta(hours=24)
        failures = checked = 0
        for doc in snapshot.documents():
            if doc.created_at > cutoff or not doc.storage_key:
                continue
            checked += 1
            ok = _object_matches(doc)
            ok = ok and doc.has_detail
            failures += 0 if ok else 1
        run.documents_checked, run.failures, run.db_dump_name = checked, failures, name
        run.status = "succeeded" if failures == 0 else "failed"
        if failures:
            run.reason = f"{failures} documents did not restore byte-for-byte or lack details"
    except Exception as exc:
        run.status, run.reason = "failed", f"{type(exc).__name__}: restore test did not complete"
    finally:
        if snapshot is not None:
            snapshot.close()
    run.finished_at = get_clock().now()
    run.save()
    return run


def _object_matches(doc: SnapshotDocument) -> bool:
    """Fetch the backed-up object, decrypt it with the escrowed master key and compare hashes."""
    from pfm.documents.infrastructure import crypto

    try:
        sealed = get_remote().get(f"objects/{doc.storage_key}")
        kek = crypto.tenant_kek(doc.tenant_id)
        data_key = crypto.open_sealed(
            kek, doc.wrapped_data_key, doc.tenant_id.bytes + b"document-data-key"
        )
        plain = crypto.open_sealed(data_key, sealed, doc.tenant_id.bytes + doc.sha256.encode())
    except Exception:
        return False
    return hashlib.sha256(plain).hexdigest() == doc.sha256
