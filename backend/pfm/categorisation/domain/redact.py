"""Remove anything personal before text leaves the household for an AI provider (research R10).

The output never holds a run of five or more digits, an e-mail address, a phone number, or more
than two characters of a UPI address's local part. Pure functions.
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_VPA = re.compile(r"([\w.+-]+)@([A-Za-z][\w-]*)")
_PHONE = re.compile(r"(?:\+?\d[\d\s-]{8,}\d)")
_DIGITS = re.compile(r"\d{5,}")


def _vpa(match: re.Match[str]) -> str:
    return f"{match.group(1)[:2]}**@{match.group(2)}"


def redact(text: str) -> str:
    """The text with e-mails, phone numbers, long digit runs and UPI local parts removed."""
    out = _EMAIL.sub("[email]", text or "")
    out = _VPA.sub(_vpa, out)
    out = _PHONE.sub("[number]", out)
    out = _DIGITS.sub("[number]", out)
    return re.sub(r"\s+", " ", out).strip()
