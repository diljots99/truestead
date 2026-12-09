"""Record salary slips, match each net pay to its bank credit, and list them.

A slip is recorded once however many times it is read (the content key). Matching never creates a
ledger entry: the salary credit is already in the ledger from the bank statement, and a payslip only
points at it. Nothing is guessed: no credit, or more than one equally likely, leaves the slip
unmatched or ambiguous for the owner to see.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from decimal import Decimal
from typing import Any

from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import ExtractYear

from pfm.common.problems import NotVisible
from pfm.ingestion.application.kinds import Extraction, GateResult
from pfm.ledger.application import payroll_port
from pfm.payroll.domain import slip as rules
from pfm.payroll.infrastructure.models import Payslip

KIND = "payslip"


def _slip(fields: dict[str, Any]) -> rules.ParsedSlip:
    raw = fields.get("slip") or {}
    return rules.ParsedSlip(
        employer=raw.get("employer", ""),
        period=dt.date.fromisoformat(raw["period"]) if raw.get("period") else None,
        earnings={k: Decimal(v) for k, v in raw.get("earnings", {}).items()},
        deductions={k: Decimal(v) for k, v in raw.get("deductions", {}).items()},
        gross=Decimal(raw["gross"]) if raw.get("gross") is not None else None,
        total_deductions=(
            Decimal(raw["total_deductions"]) if raw.get("total_deductions") is not None else None
        ),
        net=Decimal(raw["net"]) if raw.get("net") is not None else None,
    )


def gate(extracted: Extraction) -> GateResult:
    """The slip must be read in full and add up to its own printed totals."""
    if "slip" not in extracted.fields:
        return GateResult(False, "No salary slip was read from this document.")
    parsed = _slip(extracted.fields)
    problems = [*extracted.problems, *rules.tie_out(parsed)]
    checks = (
        ("Month and employer read", bool(parsed.employer) and parsed.period is not None),
        ("Figures add up", not rules.tie_out(parsed)),
    )
    if problems or parsed.period is None:
        return GateResult(False, " ".join(problems) or "The month could not be read.", checks)
    return GateResult(True, checks=checks)


def content_key(parsed: rules.ParsedSlip) -> str:
    body = {
        "employer": parsed.employer,
        "period": parsed.period.isoformat() if parsed.period else "",
        "earnings": {k: str(v) for k, v in sorted(parsed.earnings.items())},
        "deductions": {k: str(v) for k, v in sorted(parsed.deductions.items())},
        "net": str(parsed.net),
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def apply(extracted: Extraction, import_id: uuid.UUID) -> None:
    parsed = _slip(extracted.fields)
    assert parsed.period is not None and parsed.gross is not None  # the gate passed
    assert parsed.total_deductions is not None and parsed.net is not None
    row, created = Payslip.objects.get_or_create(
        content_key=content_key(parsed),
        defaults={
            "employer": parsed.employer,
            "period": parsed.period,
            "gross": parsed.gross,
            "total_deductions": parsed.total_deductions,
            "net": parsed.net,
            "earnings": {k: str(v) for k, v in parsed.earnings.items()},
            "deductions": {k: str(v) for k, v in parsed.deductions.items()},
            "import_id": import_id,
        },
    )
    if created:
        match(row)


def match(row: Payslip) -> Payslip:
    """Point the payslip at the bank credit of exactly its net pay, when there is one."""
    start, end = rules.credit_window(row.period)
    taken = set(
        Payslip.objects.exclude(id=row.id)
        .filter(matched_entry_id__isnull=False)
        .values_list("matched_entry_id", flat=True)
    )
    found = [
        (str(c.entry_id), c.entry_date)
        for c in payroll_port.credits_of(row.net, start, end)
        if c.entry_id not in taken
    ]
    entry, state = rules.pick_credit(found, row.period)
    row.matched_entry_id = uuid.UUID(entry) if entry else None
    row.match_state = state
    row.save(update_fields=["matched_entry_id", "match_state"])
    return row


def rematch_unmatched() -> dict[str, int]:
    """Try again for slips with no credit yet, for example after a bank statement is loaded."""
    counts = {"matched": 0, "unmatched": 0, "ambiguous": 0}
    for row in Payslip.objects.exclude(match_state=Payslip.Match.MATCHED).order_by("period"):
        counts[match(row).match_state] += 1
    return counts


def payslip_page(
    year: int | None, *, newest_first: bool, limit: int, offset: int
) -> tuple[list[Payslip], bool]:
    """One page of payslips and whether more follow, read with one extra row."""
    rows: QuerySet[Payslip] = Payslip.objects.all()
    if year:
        rows = rows.filter(period__year=year)
    rows = (
        rows.order_by("-period", "employer")
        if newest_first
        else rows.order_by("period", "employer")
    )
    page = list(rows[offset : offset + limit + 1])
    return page[:limit], len(page) > limit


def year_totals() -> list[dict[str, Any]]:
    """Gross, deductions and net per calendar year of the slips, newest year first (INR)."""
    rows = (
        Payslip.objects.annotate(year=ExtractYear("period"))
        .values("year")
        .annotate(
            slips=Count("id"),
            matched=Count("id", filter=Q(match_state=Payslip.Match.MATCHED)),
            gross=Sum("gross"),
            total_deductions=Sum("total_deductions"),
            net=Sum("net"),
        )
        .order_by("-year")
    )
    return [
        {
            "year": r["year"],
            "slips": r["slips"],
            "matched": r["matched"],
            "gross": str(r["gross"]),
            "total_deductions": str(r["total_deductions"]),
            "net": str(r["net"]),
        }
        for r in rows
    ]


def get_payslip(payslip_id: uuid.UUID) -> Payslip:
    row: Payslip | None = Payslip.objects.filter(id=payslip_id).first()
    if row is None:
        raise NotVisible("No such payslip.")
    return row


def present_many(rows: list[Payslip]) -> list[dict[str, Any]]:
    """Present a page with the date each matched credit was posted, in one extra query."""
    ids = [r.matched_entry_id for r in rows if r.matched_entry_id]
    dates = payroll_port.entry_dates(ids) if ids else {}
    return [present(r, dates.get(r.matched_entry_id) if r.matched_entry_id else None) for r in rows]


def present(row: Payslip, credit_date: dt.date | None = None) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "employer": row.employer,
        "period": row.period.isoformat(),
        "gross": str(row.gross),
        "total_deductions": str(row.total_deductions),
        "net": str(row.net),
        "earnings": row.earnings,
        "deductions": row.deductions,
        "match_state": row.match_state,
        "matched_entry_id": str(row.matched_entry_id) if row.matched_entry_id else None,
        "matched_entry_date": credit_date.isoformat() if credit_date else None,
    }


def upload(actor: Any, audit: Any, data: bytes, filename: str) -> dict[str, Any]:
    """Read one salary slip file and record it when it passes its gate (owner only to post)."""
    from pfm.ingestion.application import intake, posting

    result = intake.submit(actor, audit, data, filename, kind=KIND)
    imp = result.imp
    if imp.state == "ready":
        imp = posting.post_import(imp.id, actor, audit)
    return {
        "import_id": str(imp.id),
        "state": imp.state,
        "deduplicated": not result.created,
    }
