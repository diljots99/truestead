"""Built-in report readers (research R3, tasks T028).

One declarative reader per bureau over the report's extracted text. These are authored against
**synthetic** reports only: the owner's anonymised real-layout samples (task T110) are not in the
repository yet, so each reader is marked `synthetic_only` and the report screen says so. Reading is
deterministic and offline; no network is used.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from decimal import Decimal, InvalidOperation

from pfm.credit.domain.schema import (
    BUREAUS,
    ReadAccount,
    ReadDetail,
    ReadEnquiry,
    ReadFailure,
    ReadMonth,
    ReadResult,
    ReadSummary,
)

READER_VERSION = "synthetic-1"
MARKERS = {
    "cibil": ("cibil",),
    "experian": ("experian",),
    "equifax": ("equifax",),
    "crif": ("crif", "high mark"),
}
DETAIL_LABELS = {
    "name": "name",
    "pan": "pan",
    "date of birth": "dob",
    "dob": "dob",
    "address": "address",
    "phone": "phone",
    "mobile": "phone",
    "email": "email",
    "voter id": "other_id",
    "passport": "other_id",
}
_DATE = re.compile(r"^(\d{2})[-/](\d{2})[-/](\d{4})$")


def synthetic_only(bureau: str) -> bool:
    """True while a bureau has no owner-supplied real-layout sample behind its reader."""
    return True


def parse_date(raw: str | None) -> dt.date | None:
    if raw is None:
        return None
    text = raw.strip()
    if text in ("", "-", "NA", "N/A"):
        return None
    m = _DATE.match(text)
    try:
        if m:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def parse_money(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    text = raw.replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    if text in ("", "-", "NA", "N/A"):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_int(raw: str | None) -> int | None:
    value = parse_money(raw)
    return None if value is None else int(value)


def detect_bureau(text: str) -> str | None:
    head = text[:400].lower()
    for bureau in BUREAUS:
        if any(marker in head for marker in MARKERS[bureau]):
            return bureau
    return None


def _fields(block: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in block.split("\n"):
        if ":" in line:
            key, _, value = line.partition(":")
            out[key.strip().lower()] = value.strip()
    return out


def _section(text: str, name: str, following: tuple[str, ...]) -> str:
    start = re.search(rf"(?m)^{name}\s*$", text)
    if not start:
        return ""
    rest = text[start.end() :]
    ends = [m.start() for f in following if (m := re.search(rf"(?m)^{f}\s*$", rest))]
    return rest[: min(ends)] if ends else rest


def _months(raw: str) -> tuple[ReadMonth, ...]:
    months = []
    for token in raw.split():
        label, _, dpd = token.partition(":")
        try:
            year, month = label.split("-")
            first = dt.date(int(year), int(month), 1)
        except ValueError:
            continue
        code = None if dpd in ("", "-") else dpd
        days = int(dpd) if dpd.lstrip("-").isdigit() else None
        months.append(ReadMonth(first, days, code if days is None else None))
    return tuple(months)


def _account(block: str) -> ReadAccount:
    f = _fields(block)
    number = f.get("number")
    digits = re.sub(r"\D", "", number or "")
    return ReadAccount(
        lender_name=f.get("lender", ""),
        bureau_account_type=f.get("type", ""),
        ownership=(f.get("ownership") or "individual").lower().replace(" ", "_"),
        number_masked=number or None,
        number_last4=digits[-4:] if len(digits) >= 4 else None,
        open_date=parse_date(f.get("opened")),
        close_date=parse_date(f.get("closed")),
        date_reported=parse_date(f.get("reported")),
        sanctioned_amount=parse_money(f.get("sanctioned")),
        credit_limit=parse_money(f.get("limit")),
        current_balance=parse_money(f.get("balance")),
        overdue_amount=parse_money(f.get("overdue")),
        bureau_status=f.get("status") or None,
        months=_months(f.get("payments", "")),
    )


def _enquiry(line: str) -> ReadEnquiry | None:
    parts = [p.strip() for p in line.split("|")]
    when = parse_date(parts[0]) if parts else None
    if when is None or len(parts) < 2:
        return None
    return ReadEnquiry(
        when,
        parts[1],
        parts[2] or None if len(parts) > 2 else None,
        parse_money(parts[3]) if len(parts) > 3 else None,
    )


def parse_report(text: str, bureau_hint: str | None = None) -> ReadResult | ReadFailure:
    bureau = bureau_hint or detect_bureau(text)
    if bureau is None:
        return ReadFailure("The report layout was not recognised: no bureau name found at the top.")
    header = text.split("PERSONAL DETAILS")[0]
    head = _fields(header)
    score_raw = head.get("score", "")
    score_range = re.search(r"(\d{3})\s*-\s*(\d{3})", score_raw)
    score_match = re.match(r"\d+", score_raw)
    if score_match:
        status, score = "scored", int(score_match.group())
    elif score_raw.upper().startswith("NA") or "no score" in score_raw.lower():
        status, score = "no_score_insufficient_history", None
    else:
        return ReadFailure("No score block was found in the report.")
    details = []
    for line in _section(text, "PERSONAL DETAILS", ("SUMMARY", "ACCOUNTS")).split("\n"):
        key, _, value = line.partition(":")
        kind = DETAIL_LABELS.get(key.strip().lower())
        if kind and value.strip():
            details.append(ReadDetail(kind, value.strip()))
    s = _fields(_section(text, "SUMMARY", ("ACCOUNTS", "ENQUIRIES")))
    summary = ReadSummary(
        account_count=parse_int(s.get("accounts")),
        active_account_count=parse_int(s.get("active")),
        closed_account_count=parse_int(s.get("closed")),
        enquiry_count=parse_int(s.get("enquiries")),
        total_sanctioned=parse_money(s.get("total sanctioned")),
        total_balance=parse_money(s.get("total balance")),
        total_overdue=parse_money(s.get("total overdue")),
    )
    body = _section(text, "ACCOUNTS", ("ENQUIRIES",))
    blocks = [b for b in re.split(r"(?m)^Account \d+\s*$", body) if b.strip()]
    enquiries = [
        e
        for line in _section(text, "ENQUIRIES", ()).split("\n")
        if line.startswith("Enquiry:") and (e := _enquiry(line.partition(":")[2]))
    ]
    return ReadResult(
        bureau=bureau,
        report_date=parse_date(head.get("report date")),
        score_status=status,
        score=score,
        score_min=int(score_range.group(1)) if score_range else None,
        score_max=int(score_range.group(2)) if score_range else None,
        score_version_label=head.get("model") or None,
        report_ref=head.get("report no") or None,
        details=tuple(details),
        accounts=tuple(_account(b) for b in blocks),
        enquiries=tuple(enquiries),
        summary=summary,
    )


class BuiltInReader:
    """Reads a bureau report's extracted text (read_method built_in)."""

    reader_id = "built-in-synthetic"
    reader_version = READER_VERSION
    read_method = "built_in"

    def read(self, document_id: uuid.UUID, bureau_hint: str | None) -> ReadResult | ReadFailure:
        from pfm.documents.application import extraction

        text = extraction.document_text(document_id)
        if not text:
            return ReadFailure(
                "The report has no readable text yet. Try again once it has been read."
            )
        return parse_report(text, bureau_hint)
