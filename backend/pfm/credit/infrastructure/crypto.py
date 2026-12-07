"""Keyed hashes and field encryption for credit data, on the household's keys .

Nothing here stores a full identifier in the clear: personal details are sealed per kind, and the
tradeline, enquiry and report-reference keys are HMACs, so a masked number never sits in an index.
"""

from __future__ import annotations

from pfm.common import fieldcrypt

TRADELINE = "credit-tradeline"
ENQUIRY = "credit-enquiry"
REPORT_REF = "credit-report-ref"


def tradeline_key(text: str) -> bytes:
    return fieldcrypt.blind_index(TRADELINE, text)


def enquiry_key(text: str) -> bytes:
    return fieldcrypt.blind_index(ENQUIRY, text)


def report_ref_hash(text: str) -> bytes:
    return fieldcrypt.blind_index(REPORT_REF, text)


def pan_index(pan: str) -> bytes:
    return fieldcrypt.blind_index("credit-pan", pan)


def seal_detail(kind: str, value: str) -> bytes:
    return fieldcrypt.seal(f"credit-detail-{kind}", value)


def open_detail(kind: str, blob: bytes) -> str:
    return fieldcrypt.unseal(f"credit-detail-{kind}", bytes(blob))
