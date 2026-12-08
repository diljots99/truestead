"""Invented salary slips in the two-column payroll layout. No real data, no binaries committed.

The employer, holder and every figure are made up. Amounts use "Rs" because the PDF writer here
uses a plain Helvetica font; the reader also accepts the rupee sign printed by real slips.

    from generate import slip_lines, render_pdf
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_F03 = Path(__file__).resolve().parent.parent / "f03" / "generate.py"
_spec = importlib.util.spec_from_file_location("anonymised_f03_generate", _F03)
assert _spec and _spec.loader
_f03 = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("anonymised_f03_generate", _f03)
_spec.loader.exec_module(_f03)

EMPLOYER = "ACME TEST SOFTWARE PRIVATE LIMITED"
EARNINGS = (
    ("Basic", 30000, 30000),
    ("HRA", 12000, 12000),
    ("Conveyance Allowance", 0, 0),
    ("Special Allowance", 8000, 8000),
    ("Night Allowance", 0, 1500),
)
# the right-hand column of each row: PF on the first, TDS on the third, and so on
DEDUCTIONS = (("PF", 1800), ("ESI", 0), ("TDS", 2500), ("Loyalty Bonus", 0), ("Others", 0))
EXTRA_EARNINGS = (("Bonus", 0), ("Incentive", 0), ("Arrears", 0), ("Other", 2000))


def slip_lines(
    month: str = "Mar 25",
    *,
    net_style: str = "split",
    net_delta: int = 0,
    employer: str = EMPLOYER,
    extra: tuple[tuple[str, int], ...] = EXTRA_EARNINGS,
) -> list[str]:
    """The lines of one slip as the reader sees them (the layout joins each printed row)."""
    rows = []
    deductions = list(DEDUCTIONS)
    for i, (label, rate, now) in enumerate(EARNINGS):
        right = f" {deductions[i][0]} Rs {deductions[i][1]}" if i < len(deductions) else ""
        rows.append(f"{label} Rs {rate} Rs {now}{right}")
    rows += [f"{label} Rs {value}" for label, value in extra]
    rate_total = sum(r for _, r, _ in EARNINGS)
    gross, taken, honest_net = figures(extra)
    net = honest_net + net_delta
    head = [
        employer,
        "1 Test Street, Testville 000000",
        f"Salary Slip for the month of {month}",
        "Name TEST HOLDER ONE Emp ID T001",
        "Job Title Engineer Department Build",
        "Earnings Monthly Rate Current month Deductions Amount",
    ]
    total = f"Gross Earnings Rs {rate_total} Rs {gross} Gross Deductions Rs {taken}"
    if net_style == "same":
        tail = [total, f"Net Payable Rs {net} Rupees Only"]
    else:
        tail = [total, f"Rs {net}", "Net Payable", "Rupees Only"]
    return [*head, *rows, *tail, "This is a computer-generated payslip."]


def figures(
    extra: tuple[tuple[str, int], ...] = EXTRA_EARNINGS,
) -> tuple[int, int, int]:
    """(gross, deductions, net) of the invented slip."""
    gross = sum(n for _, _, n in EARNINGS) + sum(v for _, v in extra)
    taken = sum(v for _, v in DEDUCTIONS)
    return gross, taken, gross - taken


def render_pdf(lines: list[str] | None = None, **kwargs: object) -> bytes:
    rows = lines if lines is not None else slip_lines(**kwargs)  # type: ignore[arg-type]
    items = [(30.0, 800.0 - 15.0 * i, text) for i, text in enumerate(rows)]
    return _f03._pdf([items])
