"""UPI narrations to payee, VPA, reference, direction and bank (FR-024 to FR-026, R7).

The original narration is never changed. A key appears in the result only when the narration
carries it: a missing payee is absent, never guessed.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import re2  # type: ignore[import-untyped]

KEYS = ("payee", "vpa", "rrn", "direction", "bank")
LOOKS_UPI = r"(?i)(\bupi\b|[\w.\-]{2,}@[a-z]{2,})"

# ruff: noqa: E501
# Shared, versioned narration rules (reference data); readers may add their own first.
DEFAULT_RULES: list[dict[str, Any]] = [
    {
        "name": "pipe_slash",
        "pattern": r"UPI/(?P<direction>DR|CR)/(?P<rrn>\d{12})/(?P<payee>[^/]+)/(?P<bank>[^/]+)/(?P<vpa>[^/\s]+)",
        "direction_map": {"DR": "debit", "CR": "credit"},
    },
    {
        "name": "rrn_first",
        "pattern": r"UPI/(?P<rrn>\d{12})/(?P<payee>[^/]+)/(?P<vpa>[^/\s]+@[^/\s]+)(/.*)?",
    },
    {
        "name": "dash_form",
        "pattern": r"UPI-(?P<payee>[^-]+)-(?P<vpa>[\w.\-]+@[A-Za-z0-9]+)-(?P<bank>[A-Z0-9]+)-(?P<rrn>\d{12})(-.*)?",
    },
    {
        "name": "transfer_form",
        "pattern": r"(TO|BY) TRANSFER-UPI/(?P<direction>DR|CR)/(?P<rrn>\d{12})/(?P<payee>[^/]+)/(?P<bank>[^/]+)/(?P<vpa>[^/\s]*)",
        "direction_map": {"DR": "debit", "CR": "credit"},
    },
]


def parse(
    narration: str, rules: Sequence[dict[str, Any]] = ()
) -> tuple[str, dict[str, str] | None]:
    """(upi_status, parts). Statuses: not_upi, parsed, unparsed."""
    text = " ".join(narration.split())
    for rule in [*rules, *DEFAULT_RULES]:
        m = re2.fullmatch(rule["pattern"], text)
        if m is None:
            continue
        found = {k: v.strip() for k, v in m.groupdict().items() if k in KEYS and v and v.strip()}
        mapping = rule.get("direction_map") or {}
        if "direction" in found:
            mapped = mapping.get(found["direction"]) or mapping.get(found["direction"].upper())
            if mapped:
                found["direction"] = mapped
            else:
                del found["direction"]
        return "parsed", found
    if re2.search(LOOKS_UPI, text):
        return "unparsed", None
    return "not_upi", None
