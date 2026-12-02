"""Owner decisions on an import in review: account, confirmations, duplicates (FR-031)."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import pipeline, reviews
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.domain import review as rules
from pfm.ingestion.infrastructure.models import ExtractedLine, Import, LineMatch


def _get(import_id: uuid.UUID) -> Import:
    imp: Import | None = Import.objects.select_for_update().filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such import.")
    if imp.state in ("posting", "posted", "undone"):
        raise Conflict("This import is already posted. Undo it first to change it.")
    return imp


def _owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to review imports.")


@transaction.atomic
def choose_account(
    import_id: uuid.UUID, account_id: uuid.UUID, actor: Actor, audit: AuditActor
) -> Import:
    _owner(actor)
    imp = _get(import_id)
    try:
        accounts_support.get(account_id)
    except Exception as exc:
        raise NotVisible("No such account.") from exc
    imp.account_id = account_id
    imp.save(update_fields=["account_id"])
    record_audit(
        audit, "account_chosen", "ingestion_import", imp.id, after={"account": str(account_id)}
    )
    for reason in ("account_needed", "account_ambiguous"):
        reviews.resolve_item(imp, reason, audit)
    return pipeline.evaluate(imp, audit)


@transaction.atomic
def confirm(import_id: uuid.UUID, reason: str, actor: Actor, audit: AuditActor) -> Import:
    """Confirm a reason that only needs a look (a balance gap, a scanned page, ...)."""
    _owner(actor)
    imp = _get(import_id)
    if not rules.is_valid(reason):
        raise Problem("Unknown review reason.")
    if reason not in rules.CONFIRMABLE:
        raise Problem("This cannot be confirmed: correct the lines or supply a new document.")
    if not reviews.resolve_item(imp, reason, audit):
        raise NotVisible("That review item is not open.")
    return pipeline.evaluate(imp, audit)


@transaction.atomic
def decide_match(
    import_id: uuid.UUID, match_id: uuid.UUID, decision: str, actor: Actor, audit: AuditActor
) -> Import:
    """Confirm (the line IS that manual entry) or reject a proposed duplicate (FR-016)."""
    _owner(actor)
    imp = _get(import_id)
    match: LineMatch | None = LineMatch.objects.filter(id=match_id, import_obj=imp).first()
    if match is None or match.state != "proposed":
        raise NotVisible("That proposal is no longer open.")
    if decision not in ("confirm", "reject"):
        raise Problem("Decide to confirm or reject.")
    match.state = "confirmed" if decision == "confirm" else "rejected"
    match.decided_by, match.decided_at = audit.actor_id, get_clock().now()
    match.save(update_fields=["state", "decided_by", "decided_at"])
    ExtractedLine.objects.filter(id=match.line_id).update(
        dup_status="new" if decision == "reject" else "proposed_match"
    )
    record_audit(
        audit,
        f"match_{decision}",
        "ingestion_import",
        imp.id,
        after={"line": str(match.line_id), "entry": str(match.entry_id)},
    )
    reviews.resolve_item(imp, "duplicates_to_decide", audit)
    return pipeline.evaluate(imp, audit)


@transaction.atomic
def unlock(
    import_id: uuid.UUID,
    password: str,
    remember: dict[str, object] | None,
    actor: Actor,
    audit: AuditActor,
) -> Import:
    """Give the password for a locked statement; the import then reads again (FR-004)."""
    from pfm.documents.application import passwords

    _owner(actor)
    imp = _get(import_id)
    passwords.unlock(actor, audit, imp.document_id, password, remember)
    reviews.resolve_item(imp, "password_needed", audit)
    imp.state = "received"
    imp.save(update_fields=["state"])
    return pipeline.read_import(imp.id, audit)
