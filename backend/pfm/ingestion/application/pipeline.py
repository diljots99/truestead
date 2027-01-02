"""The import pipeline: stages, state machine, reading and evaluation.

The states follow data-model.md "State transitions".

`read_import` turns a stored document into staged lines; `evaluate` (also run after every
correction or decision) runs the gate, duplicate detection and account matching, opens or closes
review items, and decides `ready` or `needs_review`. Nothing here posts to the ledger.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any, cast

from django.db import transaction

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.common import events
from pfm.common.ingestion_events import ImportFailed, ImportNeedsReview
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import layout as vault_layout
from pfm.documents.application import passwords
from pfm.documents.application import services as documents
from pfm.ingestion.application import ai_reading, alerts, kinds, layouts, mappings, readers, reviews
from pfm.ingestion.domain import duplicates, engine, gate, matching, upi
from pfm.ingestion.domain.layout import Layout
from pfm.ingestion.infrastructure.models import (
    AccountImportSetting,
    ExtractedLine,
    ExtractedStatement,
    Import,
    LineMatch,
    Reader,
)

DOC_TYPES = {"bank_account": "bank_statement", "credit_card": "card_statement"}
ZERO = Decimal(0)


# ------------------------------------------------------------------ state helpers


def set_stage(imp: Import, stage: str, progress: int, state: str | None = None) -> None:
    imp.stage, imp.progress = stage, progress
    fields = ["stage", "progress"]
    if state:
        imp.state = state
        fields.append("state")
    imp.save(update_fields=fields)


def fail(imp: Import, message: str, audit: AuditActor) -> Import:
    imp.state, imp.stage, imp.error = "failed", "failed", message[:300]
    imp.save(update_fields=["state", "stage", "error"])
    record_audit(audit, "fail", "ingestion_import", imp.id, after={"error": imp.error})
    events.publish(ImportFailed(current_tenant_id(), imp.id, imp.error or ""))
    return imp


def current_lines(imp: Import) -> list[ExtractedLine]:
    st = ExtractedStatement.objects.filter(import_obj=imp).first()
    if st is None:  # a module kind keeps no staged lines
        return []
    return list(
        ExtractedLine.objects.filter(
            import_obj=imp, extraction_version=st.extraction_version
        ).order_by("ordinal")
    )


# ------------------------------------------------------------------ reading


@transaction.atomic
def read_import(import_id: uuid.UUID, audit: AuditActor = SYSTEM) -> Import:
    """Stage one import: read the document, select a reader, extract, then evaluate."""
    imp: Import = Import.objects.select_for_update().get(id=import_id)
    if imp.state not in ("received", "needs_review", "failed"):
        return imp
    set_stage(imp, "reading", 10, "reading")
    document = documents.get_document(imp.document_id)
    try:
        doc_layout = _layout(document, imp, audit)
    except vault_layout.Locked:
        reviews.open_item(imp, "password_needed", {}, audit)
        set_stage(imp, "waiting_for_password", 100, "needs_review")
        events.publish(ImportNeedsReview(current_tenant_id(), imp.id, ("password_needed",)))
        return imp
    except vault_layout.UnreadableDocument:
        return fail(imp, "This file could not be read as a statement.", audit)
    reviews.resolve_item(imp, "password_needed", audit)
    layout = layouts.to_layout(doc_layout)
    set_stage(imp, "choosing_reader", 30)
    if imp.kind == "alert":
        return alerts.read_alert_import(imp, layout, audit)
    reader = readers.select(layout, layout.kind, None if imp.kind == "statement" else imp.kind)
    if reader is None and ai_reading.enabled():
        return ai_reading.read(imp, layout, audit)
    if reader is None:
        reviews.open_item(imp, "format_unrecognised", {"input": layout.kind}, audit)
        set_stage(imp, "waiting_for_reader", 100, "needs_review")
        events.publish(ImportNeedsReview(current_tenant_id(), imp.id, ("format_unrecognised",)))
        return imp
    reviews.resolve_item(imp, "format_unrecognised", audit)
    return read_with(imp, reader, layout, audit)


def _layout(document: Any, imp: Import, audit: AuditActor) -> vault_layout.DocumentLayout:
    try:
        return vault_layout.layout(document)
    except vault_layout.Locked:
        if document.is_locked and passwords.try_unlock(
            document, audit, imp.issuer_hint, "bank_statement"
        ):
            return vault_layout.layout(document)
        raise


def read_with(imp: Import, reader: readers.ReaderDef, layout: Layout, audit: AuditActor) -> Import:
    """Run one reader over the layout, store the extraction, then evaluate."""
    set_stage(imp, "extracting", 50)
    if imp.kind not in ("statement", "alert"):
        return _read_kind(imp, reader, layout, audit)
    extraction = engine.run(reader.definition, layout)
    return store_and_evaluate(imp, reader, layout, extraction, audit)


def store_and_evaluate(
    imp: Import,
    reader: readers.ReaderDef,
    layout: Layout,
    extraction: engine.Extraction,
    audit: AuditActor,
) -> Import:
    imp.reader_key, imp.reader_version, imp.reader_kind = reader.key, reader.version, reader.kind
    if layout.kind == "sheet":
        mappings.apply_sheet_facts(imp, extraction)
    hint = mappings.reader_account(reader)
    if hint is not None and imp.account_id is None:
        imp.account_id = hint
    imp.save(update_fields=["reader_key", "reader_version", "reader_kind", "account_id"])
    _store(imp, reader, layout, extraction, audit)
    return evaluate(imp, audit)


def _read_kind(imp: Import, reader: readers.ReaderDef, layout: Layout, audit: AuditActor) -> Import:
    """A module kind (loans, investments, tax): its own gate decides, then it waits for a click."""
    kind = kinds.get(imp.kind)
    extraction = engine.run(reader.definition, layout)
    imp.reader_key, imp.reader_version, imp.reader_kind = reader.key, reader.version, reader.kind
    imp.save(update_fields=["reader_key", "reader_version", "reader_kind"])
    if kind is None:
        return fail(imp, "No module is registered for this kind of document.", audit)
    result = kind.gate(extraction)
    if not result.passed:
        reviews.open_item(
            imp, "gate_failed", {"reason": result.reason, "checks": list(result.checks)}, audit
        )
        set_stage(imp, "waiting_for_review", 100, "needs_review")
        events.publish(ImportNeedsReview(current_tenant_id(), imp.id, ("gate_failed",)))
        return imp
    set_stage(imp, "ready", 100, "ready")
    return imp


def _store(
    imp: Import, reader: readers.ReaderDef, layout: Layout, ex: engine.Extraction, audit: AuditActor
) -> None:
    d = reader.definition
    f = ex.fields
    number_index = None
    st = ExtractedStatement.objects.filter(import_obj=imp).first()
    version = (st.extraction_version + 1) if st else 1
    last4 = f.get("account_last4")
    if f.get("account_number"):
        number_index = accounts_support.blind_index_of(str(f["account_number"]))
        last4 = last4 or str(f["account_number"])[-4:]
    values: dict[str, Any] = {
        "institution_code": d.get("institution_code"),
        "statement_type": d["statement_type"],
        "period_start": f.get("period_start"),
        "period_end": f.get("period_end"),
        "opening_balance": f.get("opening_balance"),
        "closing_balance": f.get("closing_balance"),
        "previous_balance": f.get("previous_balance"),
        "total_amount_due": f.get("total_amount_due"),
        "account_last4": last4,
        "account_number_index": number_index.encode() if number_index else None,
        "holder_name": f.get("holder_name"),
        "ocr_used": layout.scanned,
        "balances_declared_by_owner": mappings.declared(imp),
        "min_confidence": (
            Decimal(str(round(layout.min_confidence, 2))) if layout.min_confidence else None
        ),
        "extraction_version": version,
        "gate_status": "not_run",
        "created_by": audit.actor_id,
    }
    if st is None:
        st = ExtractedStatement.objects.create(import_obj=imp, **values)
    else:
        for k, v in values.items():
            setattr(st, k, v)
        st.save()
    rules = d.get("narration", [])
    rows = []
    for row in ex.lines:
        if row.amount is None or row.direction is None:
            continue  # unreadable: reported in `problems`, never staged with a guessed value
        status, parts = upi.parse(row.narration, rules)
        rows.append(
            ExtractedLine(
                tenant_id=current_tenant_id(),
                import_obj=imp,
                extraction_version=version,
                ordinal=row.ordinal,
                line_date=row.date,
                narration=row.narration,
                description=row.narration,
                amount=row.amount,
                direction=row.direction,
                running_balance=row.balance,
                reference=row.reference or (parts or {}).get("rrn"),
                page=row.page,
                bbox=list(row.bbox) if row.bbox else None,
                sheet_row=row.sheet_row,
                upi_status=status,
                upi=parts,
                created_by=audit.actor_id,
            )
        )
    ExtractedLine.objects.bulk_create(rows)
    problems = list(ex.problems)
    imp.source_ref = {
        **(imp.source_ref or {}),
        "read_problems": problems[:20],
        "input": layout.kind,
    }
    imp.save(update_fields=["source_ref"])


# ------------------------------------------------------------------ evaluation


def _gate_lines(lines: list[ExtractedLine]) -> list[gate.GateLine]:
    return [
        gate.GateLine(ln.ordinal, ln.line_date, ln.amount, ln.direction, ln.running_balance)
        for ln in lines
    ]


def _find_account(imp: Import, st: ExtractedStatement) -> list[accounts_support.AccountInfo]:
    index = bytes(st.account_number_index).decode() if st.account_number_index else None
    return accounts_support.find_accounts(
        number_index=index,
        institution_code=st.institution_code,
        last4=st.account_last4,
        is_card=st.statement_type == "credit_card",
    )


def _candidates(
    account: accounts_support.AccountInfo, start: dt.date, end: dt.date
) -> list[matching.Candidate]:
    from pfm.ledger.application import ingestion_port

    return [
        matching.Candidate(
            str(c.entry_id), c.date, c.amount, c.direction, c.origin, next(iter(c.references), None)
        )
        for c in ingestion_port.candidate_entries(account.ledger_account_id, start, end)
    ]


@transaction.atomic
def evaluate(imp: Import, audit: AuditActor = SYSTEM) -> Import:
    """Gate, account, duplicates and review items from the staged lines. Idempotent."""
    imp = Import.objects.select_for_update().get(id=imp.id)
    if imp.state in ("posting", "posted", "undone"):
        return cast("Import", imp)
    st = ExtractedStatement.objects.get(import_obj=imp)
    lines = current_lines(imp)
    desired: dict[str, dict[str, Any]] = {}
    problems = list((imp.source_ref or {}).get("read_problems", []))
    is_card = st.statement_type == "credit_card"

    # -- the gate
    result = gate.run(
        statement_type=st.statement_type,
        opening=st.opening_balance,
        closing=st.closing_balance,
        previous=st.previous_balance,
        total_due=st.total_amount_due,
        lines=_gate_lines(lines),
    )
    unknown_balances = (
        st.opening_balance is None or st.closing_balance is None
        if not is_card
        else st.previous_balance is None or st.total_amount_due is None
    )
    if problems:
        result = gate.GateResult(
            "fail", result.check, reason="Some lines could not be read exactly."
        )
    st.gate_status = "pass" if result.passed else "fail"
    st.gate_check, st.gate_break_ordinal = result.check, result.break_ordinal
    st.gate_expected, st.gate_found, st.gate_note = result.expected, result.found, result.note
    st.currency = "INR"
    if problems:
        desired["reader_needs_fix"] = {"problems": problems[:10]}
        if imp.reader_kind == "household":
            Reader.objects.filter(key=imp.reader_key).update(status="needs_fix")
    elif not result.passed:
        if unknown_balances and not is_card:
            desired["opening_balance_needed"] = {"missing": _missing(st)}
        else:
            desired["gate_failed"] = {
                "check": result.check,
                "break_ordinal": result.break_ordinal,
                "expected": _s(result.expected),
                "found": _s(result.found),
                "note": result.note,
                "reason": result.reason,
            }
    if st.ocr_used:
        desired["scanned_uncertain"] = {"min_confidence": _s(st.min_confidence)}
    if imp.read_by == "ai":
        desired["ai_read_review"] = {}

    # -- the account
    account = _resolve_account(imp, st, desired)
    # -- period, outside lines
    if st.period_start and st.period_end:
        outside = [
            ln.ordinal
            for ln in lines
            if ln.line_date and not st.period_start <= ln.line_date <= st.period_end
        ]
        if outside:
            desired["lines_outside_period"] = {"ordinals": outside[:20]}
    if any(ln.line_date is None for ln in lines):
        desired.setdefault("reader_needs_fix", {"problems": ["a date could not be read exactly"]})

    # -- duplicates
    all_known = False
    if account is not None and st.period_start and st.period_end and lines:
        all_known = _duplicates(imp, st, lines, account, desired)
    else:
        sigs = duplicates.line_signatures(
            [
                duplicates.SigLine(
                    ln.line_date, ln.amount, ln.direction, ln.narration, ln.running_balance
                )
                for ln in lines
            ]
        )
        for line, sig in zip(lines, sigs, strict=True):
            line.line_signature = sig
        ExtractedLine.objects.bulk_update(lines, ["line_signature"])
        st.content_signature = duplicates.content_signature(sigs)

    # -- locked months
    if account is not None:
        from pfm.ledger.application import ingestion_port

        locked = sorted(
            {
                f"{ln.line_date:%Y-%m}"
                for ln in lines
                if ln.dup_status == "new"
                and ln.line_date
                and ingestion_port.is_locked(ln.line_date)
            }
        )
        if locked:
            desired["locked_period"] = {"months": locked}
        if st.period_start and not is_card:
            prev = accounts_support.previous_closing(account.id, st.period_start)
            base = st.trimmed_opening if st.trimmed_opening is not None else st.opening_balance
            if prev is not None and base is not None and prev != base:
                st.opening_gap = base - prev
                desired["opening_gap"] = {"gap": _s(st.opening_gap), "previous_closing": _s(prev)}
            else:
                st.opening_gap = None
    st.save()
    open_reasons = reviews.sync(imp, desired, audit)
    if all_known and not open_reasons:
        set_stage(imp, "already_imported", 100, "duplicate")
    elif open_reasons:
        set_stage(imp, "waiting_for_review", 100, "needs_review")
        events.publish(ImportNeedsReview(current_tenant_id(), imp.id, tuple(open_reasons)))
    else:
        set_stage(imp, "ready", 100, "ready")
    return cast(Import, Import.objects.get(id=imp.id))


def _s(value: Any) -> str | None:
    return None if value is None else f"{value:f}"


def _missing(st: ExtractedStatement) -> list[str]:
    return [n for n in ("opening_balance", "closing_balance") if getattr(st, n) is None]


def _resolve_account(
    imp: Import, st: ExtractedStatement, desired: dict[str, dict[str, Any]]
) -> accounts_support.AccountInfo | None:
    if imp.account_id is not None:
        return accounts_support.get(imp.account_id)
    found = _find_account(imp, st)
    if len(found) == 1:
        imp.account_id = found[0].id
        imp.save(update_fields=["account_id"])
        return found[0]
    if not found:
        desired["account_needed"] = {
            "prefill": accounts_support.prefill_for_new_account(
                institution_code=st.institution_code,
                last4=st.account_last4,
                is_card=st.statement_type == "credit_card",
            )
        }
    else:
        desired["account_ambiguous"] = {
            "candidates": [
                {"id": str(a.id), "nickname": a.nickname, "last4": a.last4} for a in found
            ]
        }
    return None


def _duplicates(
    imp: Import,
    st: ExtractedStatement,
    lines: list[ExtractedLine],
    account: accounts_support.AccountInfo,
    desired: dict[str, dict[str, Any]],
) -> bool:
    """Fill signatures, trim, classify and propose matches. True when every line is known."""
    assert st.period_start and st.period_end
    sigs = duplicates.line_signatures(
        [
            duplicates.SigLine(
                ln.line_date, ln.amount, ln.direction, ln.narration, ln.running_balance
            )
            for ln in lines
        ]
    )
    for line, sig in zip(lines, sigs, strict=True):
        line.line_signature = sig
    st.content_signature = duplicates.content_signature(sigs)
    covered = [
        p for p in accounts_support.live_statement_periods(account.id) if p not in _own_periods(imp)
    ]
    trim = duplicates.trim_period(st.period_start, st.period_end, covered)
    st.trimmed_start, st.trimmed_end, st.trimmed_opening = trim.start, trim.end, None
    if trim.mismatch:
        desired["overlap_mismatch"] = {
            "period": [st.period_start.isoformat(), st.period_end.isoformat()]
        }
    known = set(
        ExtractedLine.objects.filter(import_obj__account_id=account.id, import_obj__state="posted")
        .exclude(import_obj=imp)
        .filter(dup_status="new")
        .values_list("line_signature", flat=True)
    )
    # A card statement bills every line it lists, whatever the date (a purchase posted a day late
    # is billed on the next statement), so only lines already imported are left out of a card.
    billed = duplicates.Trim(None, None) if account.is_card else trim
    status = duplicates.classify(sigs, [ln.line_date for ln in lines], known, billed)
    kept = {
        m.line_id: m
        for m in LineMatch.objects.filter(import_obj=imp, state__in=["confirmed", "auto_confirmed"])
    }
    for line, s in zip(lines, status, strict=True):
        line.dup_status = s
    if trim.start and trim.end and not trim.empty:
        if (trim.start, trim.end) != (
            st.period_start,
            st.period_end,
        ) and st.opening_balance is not None:
            st.trimmed_opening = gate.balance_after(
                st.opening_balance,
                _gate_lines(lines),
                trim.start,
                st.statement_type == "credit_card",
            )
        _match_entries(imp, st, lines, account, trim, kept, desired)
    ExtractedLine.objects.bulk_update(lines, ["line_signature", "dup_status", "entry_id"])
    new = [ln for ln in lines if ln.dup_status not in ("already_imported", "outside_period")]
    return trim.empty or (bool(lines) and not new)


def _own_periods(imp: Import) -> list[tuple[dt.date, dt.date]]:
    return []


def _match_entries(
    imp: Import,
    st: ExtractedStatement,
    lines: list[ExtractedLine],
    account: accounts_support.AccountInfo,
    trim: duplicates.Trim,
    kept: dict[uuid.UUID, LineMatch],
    desired: dict[str, dict[str, Any]],
) -> None:
    assert trim.start and trim.end
    claimed = {str(m.entry_id) for m in kept.values()}
    rejected = {
        (m.line_id, str(m.entry_id))
        for m in LineMatch.objects.filter(import_obj=imp, state="rejected")
    }
    cands = [c for c in _candidates(account, trim.start, trim.end) if c.entry_id not in claimed]
    free = [
        matching.MatchLine(ln.ordinal, ln.line_date, ln.amount, ln.direction, ln.reference)
        for ln in lines
        if ln.dup_status == "new" and ln.id not in kept
    ]
    by_ord = {ln.ordinal: ln for ln in lines}
    assigned, ambiguous = matching.assign(free, [c for c in cands])
    LineMatch.objects.filter(import_obj=imp, state="proposed").delete()
    for line in lines:
        m = kept.get(line.id)
        if m is not None:
            line.dup_status = "matched_alert" if m.kind == "alert" else "matched_manual"
            line.entry_id = m.entry_id
    pending = False
    for a in assigned:
        line = by_ord[a.key]
        if (line.id, a.entry_id) in rejected:
            continue
        if a.kind == "alert":
            LineMatch.objects.create(
                import_obj=imp,
                line=line,
                entry_id=uuid.UUID(a.entry_id),
                kind="alert",
                score=a.score,
                reasons=list(a.reasons),
                state="auto_confirmed",
                decided_by="system",
                decided_at=_now(),
            )
            line.dup_status, line.entry_id = "matched_alert", uuid.UUID(a.entry_id)
        else:
            LineMatch.objects.create(
                import_obj=imp,
                line=line,
                entry_id=uuid.UUID(a.entry_id),
                kind="manual",
                score=a.score,
                reasons=list(a.reasons),
                state="proposed",
            )
            line.dup_status = "proposed_match"
            pending = True
    for key in ambiguous:
        by_ord[key].dup_status = "ambiguous"
        pending = True
    if pending:
        desired["duplicates_to_decide"] = {
            "lines": [
                ln.ordinal for ln in lines if ln.dup_status in ("proposed_match", "ambiguous")
            ]
        }


def _now() -> dt.datetime:
    from pfm.common.clock import get_clock

    return get_clock().now()


# ------------------------------------------------------------------ settings and auto-post


def auto_post_allowed(imp: Import) -> bool:
    """FR-023: verified, decision-free, and the account keeps the default of posting by itself."""
    if imp.state != "ready" or imp.read_by != "reader" or imp.account_id is None:
        return False
    st = ExtractedStatement.objects.get(import_obj=imp)
    if st.ocr_used or st.gate_status != "pass":
        return False
    setting = AccountImportSetting.objects.filter(account_id=imp.account_id).first()
    if setting is not None and not setting.auto_post:
        return False
    if not accounts_support.live_statement_periods(imp.account_id):
        return False  # the first statement for an account is always looked at
    return not LineMatch.objects.filter(import_obj=imp, state="proposed").exists()
