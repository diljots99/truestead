"""Deterministic suggestions for a document's type, date, issuer and expiry (research R12).

Suggestions are never facts: each carries a field, value, confidence, source and the rule set
that produced it, and the owner accepts or changes it. No model and no external call.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass
from pathlib import Path

from pfm.documents.domain.tokenise import fold

_RULES = json.loads(
    (Path(__file__).parent / "reference" / "suggestion_rules_v1.json").read_text(encoding="utf-8")
)
RULES_VERSION: str = _RULES["rules_version"]
_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_NUMERIC = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})")
_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_WORDY = re.compile(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})")
WINDOW = 48


@dataclass(frozen=True)
class Suggestion:
    field: str  # doc_type, document_date, issuer or expires_on
    value: str
    confidence: str  # high, medium or low
    source: str
    rules_version: str = RULES_VERSION


def _safe_date(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _first_date(text: str) -> dt.date | None:
    candidates: list[tuple[int, dt.date]] = []
    for m in _ISO.finditer(text):
        d = _safe_date(int(m[1]), int(m[2]), int(m[3]))
        if d:
            candidates.append((m.start(), d))
    for m in _NUMERIC.finditer(text):
        d = _safe_date(int(m[3]), int(m[2]), int(m[1]))  # day first, as in India
        if d:
            candidates.append((m.start(), d))
    for m in _WORDY.finditer(text):
        month = _MONTHS.get(m[2].lower())
        d = _safe_date(int(m[3]), month, int(m[1])) if month else None
        if d:
            candidates.append((m.start(), d))
    return min(candidates, key=lambda c: c[0])[1] if candidates else None


def _date_after(text: str, triggers: list[str]) -> dt.date | None:
    lowered = text.lower()
    for trigger in triggers:
        at = lowered.find(trigger.lower())
        if at >= 0:
            found = _first_date(text[at + len(trigger) : at + len(trigger) + WINDOW])
            if found:
                return found
    return None


def suggest(filename: str, text: str) -> list[Suggestion]:
    out: list[Suggestion] = []
    name = fold(re.sub(r"[_\-.]+", " ", filename))
    body = fold(text[:20000]) if text else ""
    for code, keywords in _RULES["types"].items():
        hits_name = any(fold(k) in name for k in keywords)
        hits_body = any(fold(k) in body for k in keywords)
        if hits_body:
            out.append(
                Suggestion("doc_type", code, "high" if hits_name else "medium", "text:keyword")
            )
            break
        if hits_name:
            out.append(Suggestion("doc_type", code, "medium", "filename"))
            break
    issued = _date_after(text, _RULES["date_triggers"])
    if issued:
        out.append(
            Suggestion("document_date", issued.isoformat(), "medium", "text:date_near_phrase")
        )
    expires = _date_after(text, _RULES["expiry_triggers"])
    if expires:
        out.append(Suggestion("expires_on", expires.isoformat(), "medium", "text:date_near_phrase"))
    for issuer in _RULES["issuers"]:
        if fold(issuer) in body or fold(issuer) in name:
            out.append(Suggestion("issuer", issuer, "medium", "text:known_issuer"))
            break
    return out
