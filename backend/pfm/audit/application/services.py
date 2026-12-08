"""record_audit(): the audit module's public interface (research R8, FR-010, FR-040c)."""

from __future__ import annotations

import contextvars
import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from django.db import connection, transaction

from pfm.audit.infrastructure.models import AuditRecord
from pfm.common.clock import get_clock
from pfm.common.tenancy import current_tenant_id

GENESIS = "0" * 64
_LONG_DIGITS = re.compile(r"\d{6,}")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
# Record ids are UUIDs, not personal identifiers: their digit runs must survive masking.
_UUID = re.compile(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")
MASKED_KEYS = {"account_number", "pan", "phone", "card_number", "policy_number"}


@dataclass(frozen=True)
class AuditActor:
    actor_type: str  # "user" or "system"
    actor_id: str
    channel: str = AuditRecord.Channel.API
    request_id: str = ""


SYSTEM = AuditActor("system", "system", AuditRecord.Channel.SYSTEM)


def mask(value: Any) -> Any:
    """Mask identifiers in before/after snapshots (constitution X: no identifiers in clear)."""
    if isinstance(value, dict):
        return {k: ("***" if k in MASKED_KEYS else mask(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    if isinstance(value, str):
        return "".join(
            part if i % 2 else _mask_text(part) for i, part in enumerate(_UUID.split(value))
        )
    return value


def _mask_text(value: str) -> str:
    value = _PAN.sub("*****####*", value)
    return _LONG_DIGITS.sub(lambda m: "*" * (len(m.group()) - 4) + m.group()[-4:], value)


def canonical(record: dict[str, Any]) -> str:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)


def compute_hash(prev_hash: str, record: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical(record)).encode()).hexdigest()


def hashed_fields(rec: AuditRecord) -> dict[str, Any]:
    return {
        "tenant_id": str(rec.tenant_id),
        "sequence": rec.sequence,
        "actor_type": rec.actor_type,
        "actor_id": rec.actor_id,
        "action": rec.action,
        "object_type": rec.object_type,
        "object_id": rec.object_id,
        "before": rec.before,
        "after": rec.after,
        "channel": rec.channel,
        "request_id": rec.request_id,
        "recorded_at": rec.recorded_at.isoformat(),
    }


class _Batch:
    """Records queued by `batch()`: the chain tip is read once and the rows go in together."""

    def __init__(self, tenant_id: Any) -> None:
        self.tenant_id = tenant_id
        self.pending: list[AuditRecord] = []
        self.tip: AuditRecord | bool | None = False  # False: not read yet

    def append(self, make: Any) -> AuditRecord:
        if self.tip is False:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(self.tenant_id)]
                )
            self.tip = AuditRecord.objects.order_by("-sequence").only("sequence", "hash").first()
        last = self.pending[-1] if self.pending else self.tip
        rec: AuditRecord = make(last)
        self.pending.append(rec)
        return rec


_batch: contextvars.ContextVar[_Batch | None] = contextvars.ContextVar("audit_batch", default=None)


@contextmanager
def batch() -> Iterator[None]:
    """Write the audit records of a bulk operation in one go, with the same chain as one by one.

    Inside the block `record_audit` only links each record to the previous one in memory; leaving
    the block inserts them all in one statement, in the caller's transaction. An exception inside
    the block discards them with the rest of the operation. A nested block joins the outer one.
    """
    if _batch.get() is not None:
        yield
        return
    state = _Batch(current_tenant_id())
    token = _batch.set(state)
    try:
        with transaction.atomic():
            yield
            if state.pending:
                AuditRecord.objects.bulk_create(state.pending)
    finally:
        _batch.reset(token)


def _link(
    tenant_id: Any,
    last: AuditRecord | None,
    actor: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: Any,
    after: Any,
) -> AuditRecord:
    rec = AuditRecord(
        tenant_id=tenant_id,
        sequence=(last.sequence + 1) if last else 1,
        actor_type=actor.actor_type,
        actor_id=str(actor.actor_id),
        action=action,
        object_type=object_type,
        object_id=str(object_id),
        before=mask(before),
        after=mask(after),
        channel=actor.channel,
        request_id=actor.request_id,
        recorded_at=get_clock().now(),
        prev_hash=last.hash if last else GENESIS,
    )
    rec.hash = compute_hash(rec.prev_hash, hashed_fields(rec))
    return rec


def record_audit(
    actor: AuditActor,
    action: str,
    object_type: str,
    object_id: Any,
    before: Any = None,
    after: Any = None,
) -> AuditRecord:
    """Append one record to the household's chain, in the caller's transaction."""
    tenant_id = current_tenant_id()
    queued = _batch.get()
    if queued is not None:
        return queued.append(
            lambda last: _link(
                tenant_id, last, actor, action, object_type, object_id, before, after
            )
        )
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(tenant_id)]
            )
        last = AuditRecord.objects.order_by("-sequence").only("sequence", "hash").first()
        rec = _link(tenant_id, last, actor, action, object_type, object_id, before, after)
        rec.save(force_insert=True)
    return rec


def verify_chain() -> tuple[bool, int, int | None]:
    """Recompute the active household's chain. Returns (ok, records checked, first bad sequence)."""
    prev, expected_seq, count = GENESIS, 1, 0
    for rec in AuditRecord.objects.order_by("sequence").iterator():
        count += 1
        if rec.sequence != expected_seq or rec.prev_hash != prev:
            return False, count, rec.sequence
        if compute_hash(rec.prev_hash, hashed_fields(rec)) != rec.hash:
            return False, count, rec.sequence
        prev, expected_seq = rec.hash, expected_seq + 1
    return True, count, None


def history(object_type: str, object_id: Any) -> list[AuditRecord]:
    return list(
        AuditRecord.objects.filter(object_type=object_type, object_id=str(object_id)).order_by(
            "sequence"
        )
    )


def history_for(
    objects: dict[str, list[str]], after: int = 0, limit: int = 100
) -> list[AuditRecord]:
    """Records for several objects at once ({object_type: [ids]}), oldest first, from `after`."""
    from django.db.models import Q

    match = Q(pk__in=[])
    for object_type, ids in objects.items():
        match |= Q(object_type=object_type, object_id__in=ids)
    return list(AuditRecord.objects.filter(match, sequence__gt=after).order_by("sequence")[:limit])


def count_recent(actor_id: str, action: str, since: Any) -> int:
    """How many times this person did this audited action since a moment (rate limiting)."""
    return int(
        AuditRecord.objects.filter(
            actor_id=str(actor_id), action=action, recorded_at__gte=since
        ).count()
    )
