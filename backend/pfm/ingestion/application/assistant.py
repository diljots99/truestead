"""The assistant connector (FR-009c, contracts/assistant-connector.md).

The owner grants an assistant scoped, redacted, expiring and revocable access. A grant is a bearer
token shown once, stored as a SHA-256 hash, and carrying the household id so the right tenant is
active before anything is read. The assistant can only study statements waiting for a reader and
create or fix readers; it cannot see the ledger, post, or delete. Every call is audited.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
import uuid
from typing import Any, cast

from django.core.cache import cache
from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.documents.application import layout as vault_layout
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor
from pfm.identity.application.scopes import CATEGORISATION_SCOPES
from pfm.ingestion.application import layouts, posting, readers
from pfm.ingestion.domain import redaction
from pfm.ingestion.infrastructure.models import (
    AssistantGrant,
    ExtractedStatement,
    Import,
    Reader,
    ReaderSample,
    ReaderVersion,
)

SCOPES = (
    "readers:read",
    "statements:read_for_review",
    "readers:validate",
    "readers:submit",
    "imports:rerun",
    *CATEGORISATION_SCOPES,
    "platform:read",
    "platform:write",
)
PLATFORM_READ = "platform:read"
PLATFORM_WRITE = "platform:write"
RATE_PER_MINUTE = 60
TOKEN_PREFIX = "tsa_"  # noqa: S105  (a public prefix, not a secret)


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can grant access"


class Forbidden(Problem):
    status = 403
    code = "scope_not_granted"
    title = "This assistant was not given that permission"


class Revoked(Problem):
    status = 401
    code = "grant_invalid"
    title = "This access is no longer valid"


class TooMany(Problem):
    status = 429
    code = "rate_limited"
    title = "Too many requests: try again in a minute"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def tenant_of(token: str) -> uuid.UUID | None:
    """The household a token belongs to (it is part of the token, which is not itself secret)."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    try:
        return uuid.UUID(hex=token[len(TOKEN_PREFIX) :].split(".", 1)[0])
    except ValueError:
        return None


@transaction.atomic
def create_grant(
    actor: Actor,
    audit: AuditActor,
    *,
    client_name: str,
    scopes: list[str],
    redaction_level: str = "standard",
    days: int = 30,
) -> tuple[AssistantGrant, str]:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to connect an assistant.")
    bad = set(scopes) - set(SCOPES)
    if bad or not scopes:
        raise Problem("Choose which of the listed permissions to give.")
    if redaction_level not in ("standard", "strict"):
        raise Problem("Redaction is standard or strict.")
    if not 1 <= days <= 90:
        raise Problem("A grant lasts between 1 and 90 days.")
    from pfm.common.tenancy import current_tenant_id

    token = f"{TOKEN_PREFIX}{current_tenant_id().hex}.{secrets.token_urlsafe(32)}"
    grant = AssistantGrant.objects.create(
        client_name=client_name.strip()[:80] or "Assistant",
        scopes=sorted(scopes),
        redaction=redaction_level,
        token_hash=_hash(token),
        granted_by=audit.actor_id,
        expires_at=get_clock().now() + dt.timedelta(days=days),
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "grant",
        "assistant_grant",
        grant.id,
        after={"client": grant.client_name, "scopes": grant.scopes, "redaction": redaction_level},
    )
    return grant, token


@transaction.atomic
def revoke(actor: Actor, audit: AuditActor, grant_id: uuid.UUID) -> AssistantGrant:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to revoke access.")
    grant = AssistantGrant.objects.filter(id=grant_id).first()
    if grant is None:
        raise NotVisible("No such assistant access.")
    if grant.revoked_at is None:
        grant.revoked_at = get_clock().now()
        grant.save(update_fields=["revoked_at"])
        record_audit(audit, "revoke", "assistant_grant", grant.id)
    return cast(AssistantGrant, grant)


def authenticate(token: str) -> AssistantGrant:
    """The live grant for this token (the household must already be active)."""
    grant = AssistantGrant.objects.filter(token_hash=_hash(token)).first()
    now = get_clock().now()
    if grant is None or grant.revoked_at is not None or grant.expires_at <= now:
        raise Revoked("Ask the owner to connect the assistant again.")
    return cast(AssistantGrant, grant)


def acting(grant: AssistantGrant) -> AuditActor:
    return AuditActor("system", f"assistant:{grant.id}", "assistant")


def require(
    grant: AssistantGrant, scope: str, tool: str, import_id: uuid.UUID | None = None
) -> None:
    """Scope check, rate limit and audit for one call; a refused call is audited too."""
    audit = acting(grant)
    after = {"tool": tool, "import_id": str(import_id) if import_id else None}
    if scope not in grant.scopes:
        record_audit(audit, "refused", "assistant_grant", grant.id, after={**after, "scope": scope})
        raise Forbidden(f"This access does not include “{scope}”.")
    key = f"assistant-rate:{grant.id}:{get_clock().now():%Y%m%d%H%M}"
    count = cache.get(key, 0) + 1
    cache.set(key, count, 120)
    if count > RATE_PER_MINUTE:
        raise TooMany("Slow down: at most 60 calls a minute.")
    AssistantGrant.objects.filter(id=grant.id).update(last_used_at=get_clock().now())
    record_audit(audit, "call", "assistant_grant", grant.id, after=after)


def grants() -> list[dict[str, Any]]:
    return [
        {
            "id": str(g.id),
            "client_name": g.client_name,
            "scopes": g.scopes,
            "redaction": g.redaction,
            "expires_at": g.expires_at,
            "revoked_at": g.revoked_at,
            "last_used_at": g.last_used_at,
            "granted_at": g.granted_at,
        }
        for g in AssistantGrant.objects.order_by("-granted_at")
    ]


def activity(grant_id: uuid.UUID) -> list[dict[str, Any]]:
    from pfm.audit.application.services import history

    rows = list(reversed(history("assistant_grant", grant_id)))[:100]
    return [
        {"at": r.recorded_at, "action": r.action, "tool": (r.after or {}).get("tool")} for r in rows
    ]


# ------------------------------------------------------------------ what the assistant may see


def _visible(imp: Import) -> bool:
    if ReaderSample.objects.filter(import_obj=imp).exists():
        return True
    return (
        imp.state == "needs_review"
        and imp.review_items.filter(
            state="open", reason__in=["format_unrecognised", "reader_needs_fix"]
        ).exists()
    )


def review_statements() -> list[dict[str, Any]]:
    out = []
    for imp in Import.objects.filter(state="needs_review").order_by("-id")[:50]:
        reasons = list(
            imp.review_items.filter(
                state="open", reason__in=["format_unrecognised", "reader_needs_fix"]
            ).values_list("reason", flat=True)
        )
        if not reasons:
            continue
        st = ExtractedStatement.objects.filter(import_obj=imp).first()
        out.append(
            {
                "import_id": str(imp.id),
                "institution_hint": st.institution_code if st else imp.issuer_hint,
                "statement_type": st.statement_type if st else None,
                "review_reason": reasons[0],
                "page_count": documents.get_document(imp.document_id).page_count,
            }
        )
    return out


def statement_layout(grant: AssistantGrant, import_id: uuid.UUID) -> dict[str, Any]:
    imp = Import.objects.filter(id=import_id).first()
    if imp is None or not _visible(imp):
        raise NotVisible("No such statement is waiting for a reader.")
    layout = layouts.to_layout(vault_layout.layout(documents.get_document(imp.document_id)))
    st = ExtractedStatement.objects.filter(import_obj=imp).first()
    names = [st.holder_name] if st and st.holder_name else []
    applied = 0
    lines = []
    for ln in layout.lines:
        text, n = redaction.redact(ln.text, grant.redaction, names)
        applied += n
        item: dict[str, Any] = {"page": ln.page, "row": ln.row, "text": text}
        if ln.words:
            item["words"] = [
                {
                    "t": redaction.redact(w.text, grant.redaction, names)[0],
                    "x0": w.x0,
                    "y0": w.y0,
                    "x1": w.x1,
                    "y1": w.y1,
                }
                for w in ln.words
            ]
        if ln.cells:
            item["cells"] = [redaction.redact(c, grant.redaction, names)[0] for c in ln.cells]
        lines.append(item)
    return {
        "import_id": str(imp.id),
        "kind": layout.kind,
        "redaction": grant.redaction,
        "redactions_applied": applied,
        "lines": lines,
    }


def reader_json(reader: Reader, *, full: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(reader.id),
        "key": reader.key,
        "name": reader.name,
        "kind": reader.kind,
        "status": reader.status,
        "current_version": reader.current_version,
        "institution_code": reader.institution_code,
        "statement_type": reader.statement_type,
    }
    if full:
        versions = list(ReaderVersion.objects.filter(reader=reader).order_by("version"))
        out["definition"] = versions[-1].definition if versions else None
        out["versions"] = [
            {
                "version": v.version,
                "samples_passed": v.samples_passed,
                "note": v.note,
                "submitted_by": v.submitted_by,
            }
            for v in versions
        ]
        out["samples"] = [
            {"import_id": str(s.import_obj_id), "role": s.role, "summary": s.expected_summary}
            for s in ReaderSample.objects.filter(reader=reader)
        ]
    return out


def list_readers() -> list[dict[str, Any]]:
    return [reader_json(r, full=False) for r in Reader.objects.filter(kind="household")]


def get_reader(reader_id: uuid.UUID) -> dict[str, Any]:
    reader = Reader.objects.filter(id=reader_id, kind="household").first()
    if reader is None:
        raise NotVisible("No such reader.")
    return reader_json(reader, full=True)


def validate_reader(body: dict[str, Any]) -> dict[str, Any]:
    return readers.validate(
        body["definition"],
        [uuid.UUID(str(i)) for i in body["sample_import_ids"]],
        uuid.UUID(str(body["reader_id"])) if body.get("reader_id") else None,
    )


def submit_reader(grant: AssistantGrant, body: dict[str, Any]) -> dict[str, Any]:
    reader = readers.submit(
        body["definition"],
        [uuid.UUID(str(i)) for i in body["sample_import_ids"]],
        f"assistant:{grant.id}",
        acting(grant),
        reader_id=uuid.UUID(str(body["reader_id"])) if body.get("reader_id") else None,
        note=body.get("note", ""),
    )
    return reader_json(reader, full=True)


def rerun_import(grant: AssistantGrant, import_id: uuid.UUID) -> Import:
    imp = Import.objects.filter(id=import_id).first()
    if imp is None or imp.state != "needs_review":
        raise NotVisible("No such statement is waiting for a reader.")
    return posting.rerun(import_id, acting(grant))


def reader_schema_doc() -> dict[str, Any]:
    import json

    from pfm.ingestion.domain.reader_schema import SCHEMA_PATH

    return {
        "schema": json.loads(SCHEMA_PATH.read_text(encoding="utf-8")),
        "examples": [r.definition for r in readers.builtins()[:2]],
    }
