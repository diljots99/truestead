"""Payment references found in a bank narration (research R8).

A reference is how two entries recorded from different statements are known to be the same
transfer. Patterns are anchored on a keyword (UPI, IMPS, NEFT, RTGS, UTR, CHQ) so a long number
that happens to appear in a narration is never mistaken for one. Values are normalised: upper
case, with no separators.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

UPI_RRN = "upi_rrn"
UTR = "utr"
IMPS_REF = "imps_ref"
CHEQUE_NO = "cheque_no"
OTHER = "other"

_UPI = re.compile(r"\bUPI\b.{0,16}?(?<!\d)(\d{12})(?!\d)")
_IMPS = re.compile(r"\bIMPS\b.{0,16}?(?<!\d)(\d{12})(?!\d)")
# NEFT and RTGS UTRs: a four-letter bank code, then 12 to 18 letters or digits (16 to 22 in all)
_UTR = re.compile(r"\b(?:NEFT|RTGS|UTR)\b[^A-Z0-9]{0,12}([A-Z]{4}[A-Z0-9]{12,18})(?![A-Z0-9])")
_CHEQUE = re.compile(r"\b(?:CHQ|CHEQUE)\b[^0-9]{0,12}(?<!\d)(\d{6})(?!\d)")

_PATTERNS = ((UPI_RRN, _UPI), (IMPS_REF, _IMPS), (UTR, _UTR), (CHEQUE_NO, _CHEQUE))


@dataclass(frozen=True)
class Reference:
    kind: str
    value: str


def normalise(value: str) -> str:
    """Upper case, letters and digits only: how a reference is stored and compared."""
    return "".join(ch for ch in value.upper() if ch.isalnum() and ch.isascii())


def extract(narration: str) -> list[Reference]:
    """Every reference in a narration, once each, in the order the patterns are listed."""
    text = narration.upper()
    found: list[Reference] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            reference = Reference(kind, normalise(match.group(1)))
            if reference not in found:
                found.append(reference)
    return found
