"""Build the contract's response shapes from domain results. Money is a decimal string with
currency; the frontend does no arithmetic on it."""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pfm.tax.domain import compare as cmp
from pfm.tax.domain.types import Computation, Line

CURRENCY = "INR"
ESTIMATE_LABEL = (
    "This is an estimate, not tax advice or a filed return. "
    "Your chartered accountant's view governs."
)


def money(value: Decimal | None) -> dict[str, str] | None:
    if value is None:
        return None
    return {
        "amount": f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):f}",
        "currency": CURRENCY,
    }


def money_req(value: Decimal) -> dict[str, str]:
    result = money(value)
    assert result is not None
    return result


def assessment_label(financial_year: int) -> str:
    return f"{financial_year + 1}-{(financial_year + 2) % 100:02d}"


def line_json(line: Line, rules_names: dict[str, str]) -> dict[str, Any]:
    return {
        "id": line.id,
        "label": line.label,
        "section": line.section,
        "section_name": line.section_name or rules_names.get(line.section, ""),
        "amount": money_req(line.amount),
        "actual_to_date": money(line.actual),
        "projected": money(line.projected),
        "status": line.status,
        "provisional": line.provisional,
        "available": line.available,
        "source_count": len(line.source_refs),
    }


def computation_json(c: Computation, names: dict[str, str]) -> dict[str, Any]:
    return {
        "regime": c.regime,
        "heads": [
            {
                "head": h.head,
                "total": money_req(h.total),
                "lines": [line_json(ln, names) for ln in h.lines],
            }
            for h in c.heads
        ],
        "gross_total_income": money_req(c.gross_total_income),
        "deductions": [line_json(ln, names) for ln in c.deductions],
        "taxable_income": money_req(c.taxable_income),
        "tax_before_rebate": money_req(c.tax_before_rebate),
        "rebate": money_req(c.rebate),
        "surcharge": money_req(c.surcharge),
        "cess": money_req(c.cess),
        "total_tax": money_req(c.total_tax),
        "sections_applied": list(c.sections_applied),
    }


def comparison_json(old: Computation, new: Computation) -> dict[str, Any]:
    c = cmp.compare(old, new)
    return {"lower_regime": c.lower_regime, "difference": money_req(c.difference)}


def basis(as_of: dt.date | None, today: dt.date) -> dt.date:
    return as_of or today
