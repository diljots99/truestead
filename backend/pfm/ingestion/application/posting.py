"""The single posting transaction (R13, FR-019 to FR-023) and undo (FR-023).

Nothing reaches the ledger until `post_import` runs, and it is all or nothing: the entries, the F02
statement, the cleared marks and the import's own state change in one database transaction.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, cast

from django.db import transaction

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.audit.application.services import batch as batch_audit
from pfm.common import events, memo
from pfm.common.clock import get_clock
from pfm.common.ingestion_events import ImportPosted
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import alerts, card_summary, kinds, pipeline, reviews
from pfm.ingestion.infrastructure.models import ExtractedLine, ExtractedStatement, Import, LineMatch
from pfm.ledger.application import ingestion_port


class NotReady(Conflict):
    code = "not_ready"
    title = "This import is not ready to post"


class LockedMonth(Problem):
    code = "locked_period"
    title = "A month in this statement is locked"


def _locked(import_id: uuid.UUID) -> Import:
    imp: Import | None = Import.objects.select_for_update().filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such import.")
    return imp


def _billed_on(day: dt.date | None, start: dt.date, end: dt.date) -> dt.date | None:
    """A card bills a line in the statement that lists it, whatever date the line prints (a purchase
    posted a day late is listed on the next statement). The entry is dated inside that statement's
    period, so the ledger agrees with the issuer's balance at each statement's end."""
    return day if day is None else min(max(day, start), end)


def _locator(line: ExtractedLine) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if line.page:
        out["page"] = line.page
    if line.sheet_row:
        out["row"] = line.sheet_row
    return out


@transaction.atomic
def post_import(
    import_id: uuid.UUID, actor: Actor, audit: AuditActor, *, auto: bool = False
) -> Import:
    """Post a ready import: new lines become entries, matched entries become Verified.

    A statement has hundreds of lines, so the work is done in bulk: lookups are remembered for the
    duration, audit records are written together and the ledger's subscribers see the new entries
    in one batch. The result (entries, chain, status) is the same as posting line by line."""
    with memo.read_scope(), batch_audit():
        return _post_import(import_id, actor, audit, auto=auto)


def _post_import(import_id: uuid.UUID, actor: Actor, audit: AuditActor, *, auto: bool) -> Import:
    imp = _locked(import_id)
    if imp.state == "posted":
        return imp  # idempotent: a retry after success changes nothing
    if imp.state != "ready":
        raise NotReady("Resolve what is waiting for review before posting.")
    if imp.kind not in ("statement",):
        return _post_kind(imp, audit)
    if imp.account_id is None:
        raise NotReady("Choose the account first.")
    if auto and not pipeline.auto_post_allowed(imp):
        raise NotReady("This import needs a click before it posts.")
    imp.state = "posting"
    imp.save(update_fields=["state"])
    st = ExtractedStatement.objects.get(import_obj=imp)
    account = accounts_support.get(imp.account_id)
    lines = pipeline.current_lines(imp)
    new = [ln for ln in lines if ln.dup_status == "new"]
    matched = [ln for ln in lines if ln.dup_status in ("matched_manual", "matched_alert")]
    locked = sorted(
        {
            f"{ln.line_date:%Y-%m}"
            for ln in new
            if ln.line_date and ingestion_port.is_locked(ln.line_date)
        }
    )
    if locked:
        raise LockedMonth("Unlock the month first, or supply a corrected statement.", months=locked)
    status = "Verified"
    start = st.trimmed_start or st.period_start
    end = st.trimmed_end or st.period_end
    billed_on = {
        str(ln.id): _billed_on(ln.line_date, start, end) if account.is_card else ln.line_date
        for ln in new
    }
    posted = ingestion_port.post_lines(
        actor,
        audit,
        account.ledger_account_id,
        account.currency,
        [
            ingestion_port.LineToPost(
                key=str(ln.id),
                date=billed_on[str(ln.id)],  # type: ignore[arg-type]
                printed_date=ln.line_date if billed_on[str(ln.id)] != ln.line_date else None,
                description=ln.description,
                amount=ln.amount,
                direction=ln.direction,
                reference=ln.reference,
                reference_kind="upi_rrn" if ln.upi and ln.upi.get("rrn") else "other",
                locator=_locator(ln),
            )
            for ln in new
        ],
        document_id=imp.document_id,
        import_id=imp.id,
        status=status,
    )
    for ln in new:
        ln.entry_id = posted[str(ln.id)]
    confirmed_entries = [ln.entry_id for ln in matched if ln.entry_id]
    ingestion_port.confirm_entry(confirmed_entries, imp.document_id, imp.id, audit.actor_id)
    ExtractedLine.objects.bulk_update(new, ["entry_id"])
    LineMatch.objects.filter(import_obj=imp, state="proposed").update(state="rejected")
    opening = st.trimmed_opening if st.trimmed_opening is not None else st.opening_balance
    closing = st.closing_balance if account.is_card is False else st.total_amount_due
    if account.is_card:
        opening = st.trimmed_opening if st.trimmed_opening is not None else st.previous_balance
    assert start and end and opening is not None and closing is not None
    statement = accounts_support.create_import_statement(
        actor, audit, account.id, start, end, opening, closing, imp.document_id
    )
    accounts_support.mark_cleared(
        actor, audit, statement, [*(ln.entry_id for ln in new if ln.entry_id), *confirmed_entries]
    )
    if account.is_card:
        _record_card(st, account, imp, [e for e in posted.values()])
    alerts.confirm_matched(imp, matched)
    alerts.flag_discrepancies(imp, account.id, start, end, lines)
    now = get_clock().now()
    imp.state, imp.statement_id = "posted", statement.id
    imp.posted_at, imp.posted_by, imp.auto_posted = now, audit.actor_id, auto
    imp.stage, imp.progress = "posted", 100
    imp.save()
    _close_superseded(imp, audit)
    record_audit(
        audit,
        "auto_post" if auto else "post",
        "ingestion_import",
        imp.id,
        after={
            "entries": len(posted),
            "matched": len(confirmed_entries),
            "statement": str(statement.id),
        },
    )
    events.publish(ImportPosted(current_tenant_id(), imp.id, imp.account_id, len(posted), auto))
    return imp


def _close_superseded(imp: Import, audit: AuditActor) -> None:
    """A replacement that posted closes the import it replaced (US2 scenario 3)."""
    old = imp.supersedes_import
    if old is None or old.state not in ("needs_review", "failed", "received"):
        return
    for item in old.review_items.filter(state="open"):
        reviews.resolve_item(old, item.reason, audit)
    old.state, old.stage = "duplicate", "replaced"
    old.save(update_fields=["state", "stage"])
    record_audit(audit, "superseded", "ingestion_import", old.id, after={"by": str(imp.id)})


def _record_card(
    st: ExtractedStatement,
    account: accounts_support.AccountInfo,
    imp: Import,
    entry_ids: list[uuid.UUID],
) -> None:
    lines = pipeline.current_lines(imp)
    purchases = sum((ln.amount for ln in lines if ln.direction == "debit"), start=pipeline.ZERO)
    payments = sum((ln.amount for ln in lines if ln.direction == "credit"), start=pipeline.ZERO)
    summary = card_summary.CardSummary(
        st.previous_balance or pipeline.ZERO,
        st.total_amount_due or pipeline.ZERO,
        st.period_start,
        st.period_end,
        st.period_end,
        purchases,
        payments,
    )
    card_summary.record(account.id, summary, imp.document_id, entry_ids)


def _post_kind(imp: Import, audit: AuditActor) -> Import:
    """A module kind: its own adapter creates its records in this transaction."""
    kind = kinds.get(imp.kind)
    if kind is None:
        raise NotReady("No module is registered for this kind of document.")
    from pfm.ingestion.application import readers
    from pfm.ingestion.domain import engine

    reader = readers.definition_of(imp.reader_key or "", imp.reader_version)
    if reader is None:
        raise NotReady("The reader that read this document is not available.")
    from pfm.documents.application import layout as vault_layout
    from pfm.documents.application import services as documents
    from pfm.ingestion.application import layouts

    layout = layouts.to_layout(vault_layout.layout(documents.get_document(imp.document_id)))
    kind.apply(engine.run(reader.definition, layout), imp.id)
    imp.state, imp.posted_at, imp.posted_by, imp.stage, imp.progress = (
        "posted",
        get_clock().now(),
        audit.actor_id,
        "posted",
        100,
    )
    imp.save()
    record_audit(audit, "post", "ingestion_import", imp.id, after={"kind": imp.kind})
    return imp


def auto_post(import_id: uuid.UUID, actor: Actor) -> Import:
    """Post by itself when the rules allow; otherwise leave the import `ready` for a click."""
    imp = Import.objects.get(id=import_id)
    if not pipeline.auto_post_allowed(imp):
        return cast(Import, imp)
    try:
        return post_import(import_id, actor, SYSTEM, auto=True)
    except Problem:
        return cast(Import, Import.objects.get(id=import_id))


@transaction.atomic
def undo_import(import_id: uuid.UUID, actor: Actor, audit: AuditActor, reason: str) -> Import:
    """Reverse every entry this import posted, in one transaction (FR-023)."""
    imp = _locked(import_id)
    if imp.state != "posted":
        raise NotReady("Only a posted import can be undone.")
    if not reason.strip():
        raise Problem("Say why you are undoing this import.")
    lines = [
        ln
        for ln in pipeline.current_lines(imp)
        if ln.entry_id and ln.dup_status not in ("matched_manual", "matched_alert")
    ]
    ingestion_port.reverse_entries(
        actor, audit, [ln.entry_id for ln in lines if ln.entry_id], reason
    )
    if imp.statement_id:
        accounts_support.retire_import_statement(audit, imp.statement_id, reason)
    imp.state, imp.stage = "undone", "undone"
    imp.undone_at, imp.undone_by = get_clock().now(), audit.actor_id
    imp.save()
    record_audit(
        audit, "undo", "ingestion_import", imp.id, after={"entries": len(lines), "reason": reason}
    )
    return imp


def rerun(import_id: uuid.UUID, audit: AuditActor) -> Import:
    """Read the document again: after a failure, an undo, or a reader fix."""
    with transaction.atomic():
        imp = _locked(import_id)
        if imp.state not in ("failed", "undone", "needs_review", "ready", "duplicate", "received"):
            raise NotReady("This import cannot be read again from where it is.")
        for item in imp.review_items.filter(state="open"):
            reviews.resolve_item(imp, item.reason, SYSTEM)
        if imp.state in ("undone", "failed"):
            imp.attempt += 1
        imp.state, imp.error = "received", None
        if imp.statement_id and imp.state == "received":
            imp.statement_id = None
        imp.save()
        record_audit(audit, "rerun", "ingestion_import", imp.id, after={"attempt": imp.attempt})
    return pipeline.read_import(import_id, audit)
