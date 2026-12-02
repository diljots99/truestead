"""Transaction alert emails: Inferred entries that the statement later confirms (FR-029, R14).

An alert is read by an alert reader (a sender-specific message pattern), becomes one Inferred
entry on the matched account at once, and waits. When the statement for that account arrives, a
matching line confirms the entry (it becomes Verified); a statement that covers the alert's date
with no matching line raises a discrepancy the owner resolves.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any, cast

from django.db import transaction

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.ingestion_events import AlertDiscrepancyRaised
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import readers, reviews
from pfm.ingestion.domain import alerts as rules
from pfm.ingestion.domain import engine
from pfm.ingestion.domain.layout import Layout
from pfm.ingestion.infrastructure.models import ExtractedLine, Import
from pfm.ledger.application import ingestion_port


def _fail(imp: Import, message: str, audit: AuditActor) -> Import:
    from pfm.ingestion.application import pipeline

    return pipeline.fail(imp, message, audit)


def read_alert_import(imp: Import, layout: Layout, audit: AuditActor) -> Import:
    """Read one alert email, post its Inferred entry, and mark the import posted."""
    from pfm.ingestion.application import pipeline

    reader = _select(layout)
    if reader is None:
        return _fail(imp, "No alert reader matches this message.", audit)
    parsed = engine.read_alert(reader.definition, layout)
    amount, direction, day = parsed.get("amount"), parsed.get("direction"), parsed.get("date")
    if not isinstance(amount, Decimal) or direction not in ("debit", "credit") or day is None:
        return _fail(imp, "The alert could not be read exactly, so nothing was recorded.", audit)
    imp.reader_key, imp.reader_version, imp.reader_kind = reader.key, reader.version, reader.kind
    last4 = parsed.get("account_last4")
    fingerprint = rules.fingerprint(last4, day, amount, direction, parsed.get("reference"))
    if (
        Import.objects.filter(kind="alert", source_ref__fingerprint=fingerprint)
        .exclude(id=imp.id)
        .exists()
    ):
        imp.source_ref = {**(imp.source_ref or {}), "fingerprint": fingerprint}
        imp.save(update_fields=["reader_key", "reader_version", "reader_kind", "source_ref"])
        pipeline.set_stage(imp, "already_imported", 100, "duplicate")
        return imp
    accounts = (
        accounts_support.find_accounts(
            number_index=None,
            institution_code=reader.definition.get("institution_code"),
            last4=last4,
            is_card=False,
        )
        if imp.account_id is None
        else [accounts_support.get(imp.account_id)]
    )
    imp.source_ref = {**(imp.source_ref or {}), "fingerprint": fingerprint, "last4": last4}
    imp.save(update_fields=["reader_key", "reader_version", "reader_kind", "source_ref"])
    if len(accounts) != 1:
        reviews.open_item(imp, "alert_account_unknown", {"last4": last4}, audit)
        pipeline.set_stage(imp, "waiting_for_review", 100, "needs_review")
        return imp
    return post_alert(imp, accounts[0], amount, direction, day, parsed, audit)


def _select(layout: Layout) -> readers.ReaderDef | None:
    for reader in [*readers.household("email"), *readers.builtins()]:
        d = reader.definition
        if d["statement_type"] == "alert" and d["input"] == "email" and engine.detects(d, layout):
            return reader
    return None


def post_alert(
    imp: Import,
    account: accounts_support.AccountInfo,
    amount: Decimal,
    direction: str,
    day: dt.date,
    parsed: dict[str, Any],
    audit: AuditActor,
) -> Import:
    from pfm.identity.application.membership import owner_actor

    actor = owner_actor()
    assert actor is not None
    description = str(parsed.get("narration_text") or parsed.get("merchant") or "Card or UPI alert")
    key = str(uuid.uuid4())
    posted = ingestion_port.post_lines(
        actor,
        audit,
        account.ledger_account_id,
        account.currency,
        [
            ingestion_port.LineToPost(
                key=key,
                date=day,
                description=description[:200],
                amount=amount,
                direction=direction,
                reference=parsed.get("reference"),
                reference_kind="upi_rrn" if parsed.get("reference") else "other",
            )
        ],
        document_id=imp.document_id,
        import_id=imp.id,
        status="Inferred",
        reason="from a transaction alert email, not yet seen on a statement",
        origin="alert",
    )
    ExtractedLine.objects.create(
        import_obj=imp,
        ordinal=1,
        line_date=day,
        narration=description[:500],
        description=description[:500],
        amount=amount,
        direction=direction,
        reference=parsed.get("reference"),
        entry_id=posted[key],
        alert_state="open",
        created_by=audit.actor_id,
    )
    imp.account_id = account.id
    imp.state, imp.stage, imp.progress = "posted", "posted", 100
    imp.auto_posted = True
    from pfm.common.clock import get_clock

    imp.posted_at, imp.posted_by = get_clock().now(), audit.actor_id
    imp.save()
    record_audit(audit, "auto_post", "ingestion_import", imp.id, after={"alert": True})
    return imp


# ------------------------------------------------------------------ reconciliation with statements


def confirm_matched(imp: Import, statement_lines: list[ExtractedLine]) -> int:
    """Statement lines that matched alert entries confirm them (called when the import posts)."""
    n = 0
    for line in statement_lines:
        if line.dup_status != "matched_alert" or line.entry_id is None:
            continue
        n += ExtractedLine.objects.filter(
            entry_id=line.entry_id, alert_state__in=["open", "discrepancy"]
        ).update(alert_state="confirmed", confirmed_by_line=line)
    return n


def flag_discrepancies(
    imp: Import, account_id: uuid.UUID, start: dt.date, end: dt.date, lines: list[ExtractedLine]
) -> list[uuid.UUID]:
    """Open alerts the statement covers but does not show become discrepancies."""
    open_alerts = [
        a
        for a in ExtractedLine.objects.filter(
            alert_state="open", import_obj__account_id=account_id, import_obj__kind="alert"
        )
        if a.line_date and start <= a.line_date <= end and a.entry_id is not None
    ]
    on_statement = {ln.entry_id for ln in lines if ln.dup_status == "matched_alert"}
    flagged = []
    for alert in open_alerts:
        if alert.entry_id in on_statement:
            continue
        alert.alert_state = "discrepancy"
        alert.save(update_fields=["alert_state"])
        flagged.append(alert.id)
        events.publish(
            AlertDiscrepancyRaised(current_tenant_id(), alert.import_obj_id, alert.entry_id)
        )
    return flagged


def discrepancies() -> list[dict[str, Any]]:
    return [
        {
            "line_id": str(a.id),
            "import_id": str(a.import_obj_id),
            "date": a.line_date,
            "description": a.description,
            "amount": {"amount": f"{a.amount:.2f}", "currency": "INR"},
            "direction": a.direction,
            "entry_id": str(a.entry_id),
        }
        for a in ExtractedLine.objects.filter(alert_state="discrepancy").order_by("line_date")
    ]


def _next_ordinal(imp: Import) -> int:
    last = ExtractedLine.objects.filter(import_obj=imp).order_by("-ordinal").first()
    return (last.ordinal if last else 0) + 1


@transaction.atomic
def resolve_discrepancy(
    line_id: uuid.UUID,
    resolution: str,
    actor: Actor,
    audit: AuditActor,
    *,
    move_to_account: uuid.UUID | None = None,
) -> ExtractedLine:
    """keep (the alert was right), dismiss (reverse it), or move (reverse and post elsewhere)."""
    if not actor.is_owner:
        raise Problem("Ask the household owner to resolve alert differences.")
    alert = (
        ExtractedLine.objects.select_for_update()
        .filter(id=line_id, alert_state="discrepancy")
        .first()
    )
    if alert is None:
        raise NotVisible("No such alert difference.")
    assert alert.entry_id is not None and alert.line_date is not None
    if resolution == "keep":
        alert.alert_state = "confirmed"
    elif resolution in ("dismiss", "move"):
        ingestion_port.reverse_entries(actor, audit, [alert.entry_id], f"alert {resolution}d")
        alert.alert_state = "dismissed"
        if resolution == "move":
            if move_to_account is None:
                raise Problem("Choose the account to move it to.")
            target = accounts_support.get(move_to_account)
            posted = ingestion_port.post_lines(
                actor,
                audit,
                target.ledger_account_id,
                target.currency,
                [
                    ingestion_port.LineToPost(
                        key="m",
                        date=alert.line_date,
                        description=alert.description,
                        amount=alert.amount,
                        direction=alert.direction,
                        reference=alert.reference,
                    )
                ],
                document_id=alert.import_obj.document_id,
                import_id=alert.import_obj_id,
                status="Inferred",
                reason="moved after an alert difference",
                origin="alert",
            )
            ExtractedLine.objects.create(
                import_obj=alert.import_obj,
                ordinal=_next_ordinal(alert.import_obj),
                line_date=alert.line_date,
                narration=alert.narration,
                description=alert.description,
                amount=alert.amount,
                direction=alert.direction,
                reference=alert.reference,
                entry_id=posted["m"],
                alert_state="open",
                created_by=audit.actor_id,
            )
    else:
        raise Problem("Resolve as keep, dismiss or move.")
    alert.save(update_fields=["alert_state"])
    record_audit(
        audit,
        f"alert_{resolution}",
        "ingestion_import",
        alert.import_obj_id,
        after={"line": str(alert.id)},
    )
    return cast(ExtractedLine, alert)
