"""Masking (research R12, R13): personal-detail masks and `mask_for_external`.

`mask_for_external` runs server side only. The personal-details section is removed wholesale and
identifier patterns are replaced by stable placeholders. Lender names, amounts, dates and statuses
are not identifiers and are kept, because a reader built from the sample is useless without them.
"""

from __future__ import annotations

import datetime as dt
import re

MASKING_VERSION = "mask_v1"

_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_AADHAAR = re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")
_PHONE = re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)")
_LONG_DIGITS = re.compile(r"(?<![\w])[0-9Xx*]{8,}(?![\w])")
_DOB_LINE = re.compile(r"(?i)(date of birth|dob)\s*[:\-]?\s*[^\n]+")
_ADDRESS_LINE = re.compile(
    r"(?i)\b(?:flat|house|plot|door)\s*no\.?|\b\d{6}\b|\bpin\s*code\b|\b(?:road|street|nagar|colony)\b"
)


def mask_detail(kind: str, value: str) -> str:
    v = value.strip()
    if kind == "pan" and len(v) >= 10:
        return f"{v[:5]}****{v[-1]}"
    if kind in ("phone", "other_id"):
        return "X" * max(len(v) - 4, 0) + v[-4:]
    if kind == "email" and "@" in v:
        local, domain = v.split("@", 1)
        return f"{local[:1]}***@{domain}"
    if kind == "dob":
        try:
            d = dt.date.fromisoformat(v)
            return f"{d.day:02d} {d.strftime('%b')} {str(d.year)[:2]}**"
        except ValueError:
            return "**/**/****"
    if kind == "address":
        words = v.split()
        return f"{words[0]} … {words[-1]}" if len(words) > 2 else "…"
    if kind == "name":
        words = v.split()
        return " ".join(w[0] + "*" * (len(w) - 1) for w in words)
    return "X" * max(len(v) - 4, 0) + v[-4:]


def mask_for_external(
    text: str, section_start: str = "PERSONAL DETAILS", section_end: str = "ACCOUNTS"
) -> str:
    """The text with the personal section removed and identifier patterns replaced."""
    start = text.find(section_start)
    if start != -1:
        end = text.find(section_end, start + len(section_start))
        removed = "\u2039PERSONAL DETAILS REMOVED\u203a\n"
        text = text[:start] + removed + (text[end:] if end != -1 else "")
    seen: dict[str, str] = {}

    def placeholder(prefix: str, raw: str, keep: str = "") -> str:
        key = f"{prefix}:{raw}"
        if key not in seen:
            n = sum(1 for k in seen if k.startswith(prefix + ":")) + 1
            seen[key] = f"\u2039{prefix}-{n}{keep}\u203a"
        return seen[key]

    text = _DOB_LINE.sub(lambda m: placeholder("DOB", m.group(0)), text)
    text = _EMAIL.sub(lambda m: placeholder("EMAIL", m.group(0)), text)
    text = _PAN.sub(lambda m: placeholder("PAN", m.group(0)), text)
    text = _PHONE.sub(lambda m: placeholder("PHONE", m.group(0)), text)
    text = _AADHAAR.sub(lambda m: placeholder("ID", m.group(0)), text)
    text = _LONG_DIGITS.sub(lambda m: placeholder("ACCT", m.group(0), f" …{m.group(0)[-4:]}"), text)
    lines = []
    for line in text.split("\n"):
        lines.append("\u2039ADDRESS REMOVED\u203a" if _ADDRESS_LINE.search(line) else line)
    return "\n".join(lines)
