"""The `loan_soa` statement kind for F03 ingestion (research R10).

The reader extracts the period, the opening and closing principal and the rows; the gate checks
that they add up; `apply` records the statement once the owner confirms the import. A failing gate
sends the document to review and posts nothing. Which loan it belongs to is chosen by the owner
at upload (`fields["loan_id"]`)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.accounts.application import loan_port
from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Problem
from pfm.ingestion.application import kinds
from pfm.ingestion.application.kinds import GateResult
from pfm.ingestion.domain.engine import Extraction
from pfm.loans.application import soa
from pfm.loans.domain import soa as domain
from pfm.loans.domain.soa import SoaRowFact
from pfm.loans.infrastructure.models import Loan

KEY = "loan_soa"


def _dec(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _sections(extracted: Extraction) -> list[dict[str, Any]]:
    """One section per loan: a statement covering several loans carries a `loans` list, each
    with its own loan, period, principals and rows (split by loan number at review)."""
    f = extracted.fields
    return list(f["loans"]) if "loans" in f else [f]


def parse_section(section: dict[str, Any]) -> tuple[Decimal, Decimal, list[SoaRowFact]]:
    try:
        rows = [
            SoaRowFact(
                int(r["row_no"]),
                dt.date.fromisoformat(str(r["row_date"])),
                str(r["kind"]),
                _dec(r.get("principal")),
                _dec(r.get("interest")),
                _dec(r.get("charges")),
                _dec(r.get("total")),
                r.get("reference"),
            )
            for r in section.get("rows", [])
        ]
        return (
            Decimal(str(section["opening_principal"])),
            Decimal(str(section["closing_principal"])),
            rows,
        )
    except (KeyError, ValueError, ArithmeticError) as exc:
        raise Problem(
            "The statement is missing its opening or closing principal, or a row."
        ) from exc


def gate(extracted: Extraction) -> GateResult:
    """Every loan on the statement must add up, or the whole document goes to review."""
    checks = []
    for n, section in enumerate(_sections(extracted), start=1):
        try:
            opening, closing, rows = parse_section(section)
        except Problem as exc:
            return GateResult(False, str(exc))
        result = domain.gate(opening, closing, rows)
        if not result.passed:
            return GateResult(False, result.reason)
        checks.append((f"loan {n}: opening + rows = closing", True))
    return GateResult(True, "The statement adds up.", tuple(checks))


def apply(extracted: Extraction, import_id: uuid.UUID) -> None:
    for section in _sections(extracted):
        opening, closing, rows = parse_section(section)
        loan = Loan.objects.get(id=section["loan_id"])
        account = loan_port.system_loan_account(loan.financial_account_id)
        assert account is not None
        soa.record_imported(
            SYSTEM,
            loan,
            account,
            period_start=dt.date.fromisoformat(str(section["period_start"])),
            period_end=dt.date.fromisoformat(str(section["period_end"])),
            opening=opening,
            closing=closing,
            rows=rows,
            document_id=extracted.fields.get("document_id"),
            reader_ref=extracted.reader_key,
        )


def register() -> None:
    kinds.register(kinds._SimpleKind(KEY, gate, apply))
