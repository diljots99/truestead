"""Parsed-document DTOs (Form 16, salary slip, challan, AIS, 26AS) and the tie-out rule.

Every reader (built-in, household assistant-built, optional AI with the owner's own key) must emit
these shapes. A document is used only when its own totals tie out; otherwise it is `needs_review`
and nothing from it is used (FR-015a, Principle III)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.tax.domain.types import ZERO

READ = "read"
NEEDS_REVIEW = "needs_review"
TOLERANCE = Decimal("0.01")


@dataclass(frozen=True)
class Form16:
    employer: str
    financial_year: int
    gross_salary: Decimal
    exemptions: dict[str, Decimal]
    tds_by_quarter: tuple[Decimal, ...]
    total_tds: Decimal  # as stated in the document


@dataclass(frozen=True)
class SalarySlip:
    employer: str
    month: str  # YYYY-MM
    gross: Decimal
    deductions: tuple[Decimal, ...]
    net: Decimal  # as stated in the document
    tds: Decimal = ZERO


@dataclass(frozen=True)
class Challan:
    kind: str  # advance_tax | self_assessment
    paid_on: dt.date
    components: tuple[Decimal, ...]  # tax, surcharge, cess, interest, fee
    total: Decimal  # as stated in the document
    reference: str = ""


@dataclass(frozen=True)
class AisRow:
    category: str
    source_name: str
    period_from: dt.date
    period_to: dt.date
    reported_amount: Decimal
    reported_tds: Decimal | None = None
    source_key: str = ""  # hashed deductor identifier; the raw TAN is never stored


@dataclass(frozen=True)
class AisDocument:
    kind: str  # "ais" | "form_26as"
    financial_year: int
    rows: tuple[AisRow, ...]
    stated_total: Decimal
    stated_tds_total: Decimal | None = None
    reader: str = "manual"
    extra: dict[str, str] = field(default_factory=dict)


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= TOLERANCE


def tie_out(doc: Form16 | SalarySlip | Challan | AisDocument) -> list[str]:
    """Return the ways the document's own totals disagree; empty means it ties out."""
    problems: list[str] = []
    if isinstance(doc, Form16):
        if not _close(sum(doc.tds_by_quarter, ZERO), doc.total_tds):
            problems.append("Quarterly tax deducted does not add up to the stated total.")
    elif isinstance(doc, SalarySlip):
        if not _close(doc.gross - sum(doc.deductions, ZERO), doc.net):
            problems.append("Gross less deductions does not equal the stated net pay.")
    elif isinstance(doc, Challan):
        if not _close(sum(doc.components, ZERO), doc.total):
            problems.append("The challan parts do not add up to the stated total.")
    else:
        if not _close(sum((r.reported_amount for r in doc.rows), ZERO), doc.stated_total):
            problems.append("The items do not add up to the stated total.")
        if doc.stated_tds_total is not None and not _close(
            sum((r.reported_tds or ZERO for r in doc.rows), ZERO), doc.stated_tds_total
        ):
            problems.append("The tax deducted on the items does not add up to the stated total.")
    return problems


def status(doc: Form16 | SalarySlip | Challan | AisDocument) -> str:
    return READ if not tie_out(doc) else NEEDS_REVIEW
