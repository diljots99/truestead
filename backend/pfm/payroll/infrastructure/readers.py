"""The built-in salary slip reader: a detection definition plus a reviewed hook.

The generic engine reads one table of dated rows; a slip is a two-column form, so the hook reads the
whole text layer with `pfm.payroll.domain.slip` and hands over `fields["slip"]`.
"""

from __future__ import annotations

from typing import Any

from pfm.payroll.domain import slip

KEY = "payroll.salary_slip.pdf"
HOOK = "read_salary_slip"


def definition() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "key": KEY,
        "name": "Salary slip",
        "statement_type": "document",
        "document_kind": "payslip",
        "input": "pdf",
        "detect": {
            "min_score": 70,
            "markers": [
                {"pattern": r"Salary Slip for the month of", "weight": 50, "region": "first_page"},
                {"pattern": r"Gross Earnings", "weight": 30},
            ],
        },
        "fields": {},
        "conventions": {
            "date_formats": ["DD-MMM-YYYY"],
            "amount": {"decimal": ".", "thousands": ",", "negative": "brackets"},
        },
        "hooks": [HOOK],
    }


def hook(definition: dict[str, Any], layout: Any, out: Any) -> None:
    parsed = slip.parse([line.text for line in layout.lines])
    out.problems.extend(parsed.problems)
    if parsed.period is None or parsed.gross is None or parsed.net is None:
        return
    out.fields["slip"] = {
        "employer": parsed.employer,
        "period": parsed.period.isoformat(),
        "earnings": {k: str(v) for k, v in parsed.earnings.items()},
        "deductions": {k: str(v) for k, v in parsed.deductions.items()},
        "gross": str(parsed.gross),
        "total_deductions": str(parsed.total_deductions),
        "net": str(parsed.net),
    }
