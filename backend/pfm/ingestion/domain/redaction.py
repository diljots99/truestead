"""Identifier masking for the assistant connector and optional AI reading (FR-035, R9).

`standard` masks account and card numbers, PAN, phone numbers and email addresses; `strict` also
masks the holder's name. Masking is deterministic and keeps the last four digits only.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

_LONG_DIGITS = re.compile(r"(?<!\d)(?:\d[ -]?){8,18}\d(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{9}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NAME_LABEL = re.compile(
    r"(?i)\b(customer(?: name)?|account holder|holder|name|dear|mr\.?|mrs\.?|ms\.?)(\s*:\s*|\s+)([A-Za-z][A-Za-z.' ]{2,40})"  # noqa: E501
)


def _mask_digits(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return "X" * (len(digits) - 4) + digits[-4:]


def redact(text: str, level: str = "standard", names: Iterable[str] = ()) -> tuple[str, int]:
    """(redacted text, number of replacements)."""
    count = 0

    def sub(
        pattern: re.Pattern[str], repl: str | Callable[[re.Match[str]], str], value: str
    ) -> str:
        nonlocal count
        value, n = pattern.subn(repl, value)
        count += n
        return value

    out = sub(_PAN, "[PAN]", text)
    out = sub(_EMAIL, "[email]", out)
    out = sub(_PHONE, "[phone]", out)
    out = sub(_LONG_DIGITS, _mask_digits, out)
    if level == "strict":
        out = sub(_NAME_LABEL, lambda m: f"{m.group(1)}{m.group(2)}[name]", out)
        for name in sorted({n for n in names if n and n.strip()}, key=len, reverse=True):
            out = sub(re.compile(re.escape(name.strip()), re.IGNORECASE), "[name]", out)
    return out, count
