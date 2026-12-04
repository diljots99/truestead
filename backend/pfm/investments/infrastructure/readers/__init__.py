"""Built-in readers for the investment statements: a detection definition plus a reviewed hook.

The generic engine reads one table of dated rows; these statements hold several sections (a folio
with several schemes, an account with several holdings) each with its own balances, so the hook
reads the whole text layer and hands over `sections` and `transactions` (see `statements`)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pfm.investments.infrastructure.readers import statements

PARSERS: dict[str, Callable[..., statements.Parsed]] = {
    "cas_mf": statements.parse_cas_mf,
    "cas_demat": statements.parse_cas_demat,
    "epf_passbook": statements.parse_epf_passbook,
    "nps_statement": statements.parse_nps_statement,
}

_MARKERS = {
    "cas_mf": ("Consolidated Account Statement", "Folio No:"),
    "cas_demat": ("Depository Statement of Holdings", "BO ID:"),
    "epf_passbook": ("EPF Member Passbook", "Member ID:"),
    "nps_statement": ("NPS Transaction Statement", "PRAN:"),
}
_NAMES = {
    "cas_mf": "Mutual fund consolidated statement",
    "cas_demat": "Depository statement",
    "epf_passbook": "EPF passbook",
    "nps_statement": "NPS statement",
}


def definition(kind: str) -> dict[str, Any]:
    """The reader definition for one kind: detection markers, conventions and its hook."""
    first, second = _MARKERS[kind]
    return {
        "schema_version": 1,
        "key": f"investments.{kind}.pdf",
        "name": _NAMES[kind],
        "statement_type": "document",
        "document_kind": kind,
        "input": "pdf",
        "detect": {
            "min_score": 70,
            "markers": [
                {"pattern": first, "weight": 50, "region": "first_page"},
                {"pattern": second, "weight": 30},
            ],
        },
        "fields": {
            "holder_name": {
                "pattern": r"^Holder:\s*(?P<value>.+)$",
                "type": "text",
                "region": "first_page",
            }
        },
        "conventions": {
            "date_formats": ["DD-MMM-YYYY"],
            "amount": {"decimal": ".", "thousands": ",", "negative": "brackets"},
        },
        "hooks": [f"read_{kind}"],
    }


def hook_for(kind: str) -> Callable[[dict[str, Any], Any, Any], None]:
    parser = PARSERS[kind]

    def hook(definition: dict[str, Any], layout: Any, out: Any) -> None:
        parsed = parser([line.text for line in layout.lines])
        out.fields["sections"] = parsed.sections
        out.fields["transactions"] = parsed.transactions
        out.problems.extend(parsed.problems)

    return hook


def register(register_hook: Callable[[str, Any], None]) -> dict[str, list[dict[str, Any]]]:
    """Register every hook and return the reader set per kind."""
    for kind in PARSERS:
        register_hook(f"read_{kind}", hook_for(kind))
    return {kind: [definition(kind)] for kind in PARSERS}
