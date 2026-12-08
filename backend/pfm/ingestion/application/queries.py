"""Read models for the API: imports, lines, review queue, posted today, month overview, settings."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Any

from django.db.models import Count

from pfm.accounts.application import ingestion_support as accounts_support
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.identity.application.membership import current_tenant
from pfm.ingestion.domain import review as review_rules
from pfm.ingestion.infrastructure.models import (
    AccountImportSetting,
    ExtractedLine,
    ExtractedStatement,
    Import,
    LineMatch,
    ReviewItem,
)

ACTION_TEXT = {
    "password_needed": "Enter the password for this file",
    "account_needed": "Choose the account, or create it from the statement",
    "account_ambiguous": "Choose which account this statement belongs to",
    "format_unrecognised": "Map the columns, or ask your assistant to add a reader",
    "reader_needs_fix": (
        "The reader missed some lines: ask your assistant to fix it, or supply another file"
    ),
    "gate_failed": (
        "The lines do not add up to the statement's balances: "
        "correct a line or supply a complete file"
    ),
    "duplicates_to_decide": "Decide which lines are entries you already recorded",
    "locked_period": "A month is locked: unlock it or supply a corrected statement",
    "scanned_uncertain": "This was read from a scan: check the numbers against the page",
    "overlap_mismatch": (
        "This statement overlaps an earlier one in the middle: supply a complete file"
    ),
    "opening_gap": "The opening balance differs from the last statement's closing balance",
    "opening_balance_needed": "Enter the opening and closing balances shown on the statement",
    "lines_outside_period": "Some lines fall outside the statement's period: confirm them",
    "alert_account_unknown": "Choose the account this alert belongs to",
    "ai_read_review": "This was read by your AI provider: check it before posting",
}


def money(value: Any, currency: str = "INR") -> dict[str, str] | None:
    return (
        None
        if value is None
        else {"amount": Money(value, currency).as_string(), "currency": currency}
    )


def review_json(item: ReviewItem) -> dict[str, Any]:
    return {
        "reason": item.reason,
        "detail": item.detail,
        "action": ACTION_TEXT[item.reason],
        "actions": list(review_rules.actions(item.reason)),
        "import_id": str(item.import_obj_id),
    }


def open_reasons(import_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    """The open review reasons of each import, oldest first (one query for all of them)."""
    out: dict[uuid.UUID, list[str]] = {i: [] for i in import_ids}
    rows = (
        ReviewItem.objects.filter(import_obj_id__in=list(import_ids), state="open")
        .order_by("created_at")
        .values_list("import_obj_id", "reason")
    )
    for import_id, reason in rows:
        out[import_id].append(reason)
    return out


def summaries(imps: Sequence[Import]) -> list[dict[str, Any]]:
    """`summary` for many imports in a constant number of queries (never one per import)."""
    ids = [i.id for i in imps]
    statements = {
        st.import_obj_id: st for st in ExtractedStatement.objects.filter(import_obj_id__in=ids)
    }
    reasons = open_reasons(ids)
    counts: dict[tuple[uuid.UUID, int], int] = {
        (import_id, version): n
        for import_id, version, n in ExtractedLine.objects.filter(import_obj_id__in=ids)
        .values_list("import_obj_id", "extraction_version")
        .annotate(n=Count("id"))
        .order_by()
    }
    out = []
    for imp in imps:
        st = statements.get(imp.id)
        out.append(
            {
                "id": str(imp.id),
                "document_id": str(imp.document_id),
                "kind": imp.kind,
                "source": imp.source,
                "state": imp.state,
                "stage": imp.stage,
                "progress": imp.progress,
                "account_id": str(imp.account_id) if imp.account_id else None,
                "institution_code": st.institution_code if st else None,
                "reader": f"{imp.reader_key}@{imp.reader_version}" if imp.reader_key else None,
                "period_start": st.period_start if st else None,
                "period_end": st.period_end if st else None,
                "line_count": counts.get((imp.id, st.extraction_version), 0) if st else None,
                "review_reasons": reasons[imp.id],
                "auto_posted": imp.auto_posted,
                "posted_at": imp.posted_at,
                "created_at": imp.created_at,
            }
        )
    return out


def summary(imp: Import) -> dict[str, Any]:
    return summaries([imp])[0]


def detail(imp: Import) -> dict[str, Any]:
    out = summary(imp)
    st = ExtractedStatement.objects.filter(import_obj=imp).first()
    items = list(ReviewItem.objects.filter(import_obj=imp, state="open").order_by("created_at"))
    out["review"] = [review_json(i) for i in items]
    out["error"] = imp.error
    out["statement_id"] = str(imp.statement_id) if imp.statement_id else None
    out["candidate_accounts"] = []
    for item in items:
        if item.reason == "account_ambiguous":
            out["candidate_accounts"] = [
                {"account_id": c["id"], "name": c["nickname"], "last4": c["last4"]}
                for c in item.detail.get("candidates", [])
            ]
    if st is None:
        out.update(statement=None, gate={"status": "not_run"}, summary=None)
        return out
    cur = st.currency
    out["statement"] = {
        "statement_type": st.statement_type,
        "period_start": st.period_start,
        "period_end": st.period_end,
        "opening_balance": money(st.opening_balance, cur),
        "closing_balance": money(st.closing_balance, cur),
        "previous_balance": money(st.previous_balance, cur),
        "total_amount_due": money(st.total_amount_due, cur),
        "account_last4": st.account_last4,
        "holder_name": st.holder_name,
        "opening_gap": money(st.opening_gap, cur),
        "trimmed_start": st.trimmed_start,
        "trimmed_end": st.trimmed_end,
        "balances_declared_by_owner": st.balances_declared_by_owner,
        "ocr_used": st.ocr_used,
    }
    out["gate"] = {
        "status": st.gate_status,
        "check": st.gate_check,
        "break_ordinal": st.gate_break_ordinal,
        "expected": money(st.gate_expected, cur),
        "found": money(st.gate_found, cur),
        "note": st.gate_note,
    }
    counts = dict(
        ExtractedLine.objects.filter(import_obj=imp, extraction_version=st.extraction_version)
        .values_list("dup_status")
        .annotate(n=Count("id"))
    )
    out["summary"] = {
        "new_lines": counts.get("new", 0),
        "already_imported": counts.get("already_imported", 0),
        "matched": counts.get("matched_manual", 0) + counts.get("matched_alert", 0),
        "proposed": counts.get("proposed_match", 0) + counts.get("ambiguous", 0),
    }
    return out


def line_json(line: ExtractedLine, currency: str = "INR") -> dict[str, Any]:
    return {
        "id": str(line.id),
        "ordinal": line.ordinal,
        "line_date": line.line_date,
        "narration": line.narration,
        "description": line.description,
        "amount": money(line.amount, currency),
        "direction": line.direction,
        "running_balance": money(line.running_balance, currency),
        "reference": line.reference,
        "location": {"page": line.page, "bbox": line.bbox, "sheet_row": line.sheet_row},
        "upi_status": line.upi_status,
        "upi": line.upi,
        "dup_status": line.dup_status,
        "entry_id": str(line.entry_id) if line.entry_id else None,
        "corrected": line.corrected,
    }


def lines_page(
    imp: Import, cursor: int | None, limit: int, dup_status: str | None
) -> dict[str, Any]:
    st = ExtractedStatement.objects.get(import_obj=imp)
    qs = ExtractedLine.objects.filter(import_obj=imp, extraction_version=st.extraction_version)
    if dup_status:
        qs = qs.filter(dup_status=dup_status)
    if cursor:
        qs = qs.filter(ordinal__gt=cursor)
    rows = list(qs.order_by("ordinal")[: limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    return {
        "results": [line_json(r, st.currency) for r in rows],
        "next_cursor": str(rows[-1].ordinal) if more else None,
    }


def matches(imp: Import) -> list[dict[str, Any]]:
    from pfm.ledger.application import ingestion_port

    rows = list(LineMatch.objects.filter(import_obj=imp).order_by("line__ordinal"))
    found = ingestion_port.entry_summaries([m.entry_id for m in rows])
    out = []
    for m in rows:
        entry = found.get(m.entry_id)
        out.append(
            {
                "id": str(m.id),
                "line_id": str(m.line_id),
                "entry_id": str(m.entry_id),
                "kind": m.kind,
                "state": m.state,
                "reasons": list(m.reasons),
                "score": m.score,
                "entry_summary": entry,
            }
        )
    return out


def _month_bounds(month: str) -> tuple[dt.date, dt.date]:
    """First day of the month and of the next, so a date range (indexable) replaces EXTRACT."""
    year, mon = (int(x) for x in month.split("-"))
    first = dt.date(year, mon, 1)
    return first, (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def import_page(
    cursor: str | None,
    limit: int,
    *,
    state: str | None = None,
    account_id: str | None = None,
    month: str | None = None,
    kind: str | None = None,
) -> dict[str, Any]:
    qs = Import.objects.all()
    if state:
        qs = qs.filter(state=state)
    if account_id:
        qs = qs.filter(account_id=account_id)
    if kind:
        qs = qs.filter(kind=kind)
    if month:
        try:
            first, after = _month_bounds(month)
        except ValueError:  # not a real month: nothing matches
            return {"results": [], "next_cursor": None}
        qs = qs.filter(statement_data__period_end__gte=first, statement_data__period_end__lt=after)
    if cursor:
        qs = qs.filter(id__lt=uuid.UUID(cursor))
    rows = list(qs.order_by("-id")[: limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    return {
        "results": summaries(rows),
        "next_cursor": str(rows[-1].id) if more else None,
    }


def review_queue(cursor: str | None, limit: int) -> dict[str, Any]:
    qs = ReviewItem.objects.filter(state="open", import_obj__state="needs_review")
    if cursor:
        qs = qs.filter(id__lt=uuid.UUID(cursor))
    rows = list(qs.order_by("-id")[: limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    return {
        "results": [review_json(r) for r in rows],
        "next_cursor": str(rows[-1].id) if more else None,
    }


def posted_today() -> list[dict[str, Any]]:
    tz = _tz()
    today = household_today(current_tenant().time_zone)
    start = dt.datetime.combine(today, dt.time.min, tzinfo=tz)
    end = dt.datetime.combine(today + dt.timedelta(days=1), dt.time.min, tzinfo=tz)
    rows = Import.objects.filter(state="posted", posted_at__gte=start, posted_at__lt=end)
    return summaries(list(rows.order_by("-posted_at")))


def _tz() -> dt.tzinfo:
    import zoneinfo

    return zoneinfo.ZoneInfo(current_tenant().time_zone)


def settings_for(account_id: uuid.UUID) -> dict[str, Any]:
    row = AccountImportSetting.objects.filter(account_id=account_id).first()
    return {
        "account_id": str(account_id),
        "auto_post": True if row is None else row.auto_post,
        "default_issuer_hint": row.default_issuer_hint if row else None,
    }


def set_settings(
    account_id: uuid.UUID, auto_post: bool, hint: str | None, by: str
) -> dict[str, Any]:
    accounts_support.get(account_id)
    AccountImportSetting.objects.update_or_create(
        tenant_id=current_tenant().id,
        account_id=account_id,
        defaults={"auto_post": auto_post, "default_issuer_hint": hint, "created_by": by},
    )
    return settings_for(account_id)


def month_overview(month: str) -> dict[str, Any]:
    first, after = _month_bounds(month)
    accounts = accounts_support.open_accounts()
    by_account: dict[uuid.UUID, list[Import]] = {a.id: [] for a in accounts}
    month_imports = Import.objects.filter(
        account_id__in=list(by_account),
        statement_data__period_end__gte=first,
        statement_data__period_end__lt=after,
    ).order_by("-created_at")
    for found in month_imports:
        by_account[found.account_id].append(found)  # type: ignore[index]
    rows = []
    shown: list[tuple[Any, str, Import | None]] = []
    for account in accounts:
        imports = by_account[account.id]
        posted = next((i for i in imports if i.state == "posted"), None)
        waiting = next((i for i in imports if i.state == "needs_review"), None)
        verified = next((i for i in imports if i.state == "ready"), None)
        processing = next(
            (i for i in imports if i.state in ("received", "reading", "posting")), None
        )
        if posted:
            status, imp = "posted", posted
        elif waiting:
            status, imp = "in_review", waiting
        elif verified:
            status, imp = "verified", verified
        elif processing:
            status, imp = "processing", processing
        elif account.statements_expected:
            status, imp = "missing", None
        else:
            status, imp = "not_expected", None
        shown.append((account, status, imp))
    reasons = open_reasons([imp.id for _, _, imp in shown if imp])
    for account, status, imp in shown:
        rows.append(
            {
                "account_id": str(account.id),
                "name": account.nickname,
                "last4": account.last4,
                "status": status,
                "import_id": str(imp.id) if imp else None,
                "review_reasons": reasons[imp.id] if imp else [],
                "coverage_link": "/coverage" if status == "missing" else None,
            }
        )
    totals = {
        s: sum(1 for r in rows if r["status"] == s)
        for s in ("posted", "verified", "in_review", "processing", "missing")
    }
    return {"month": month, "accounts": rows, "totals": totals}
