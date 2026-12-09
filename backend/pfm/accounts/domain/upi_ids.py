"""UPI id normalisation (spec 024, R1). Pure."""

from __future__ import annotations

import re

_UPI_ID = re.compile(r"[a-z0-9][\w.\-]{0,99}@[a-z][a-z0-9.\-]{1,29}")
IN_TEXT = re.compile(r"[\w.\-]{2,}@[A-Za-z]{2,}")


def normalise(value: str) -> str:
    """Trimmed and lower case: how a UPI id is stored and compared."""
    return (value or "").strip().lower()


def is_valid(value: str) -> bool:
    return _UPI_ID.fullmatch(normalise(value)) is not None


def in_text(text: str) -> list[str]:
    """Every UPI id found in a narration, normalised, in order."""
    return [normalise(m.group(0)) for m in IN_TEXT.finditer(text or "")]
