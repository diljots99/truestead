"""The Excel renderer (T058): one sheet per statement and schedule, a Check sheet, exact decimals.

It receives the frozen result JSON (money as decimal strings, only masked identifiers) and writes
`Decimal` cells, never floats. Text that could run as a formula is prefixed so Excel shows it as text.
"""

from __future__ import annotations

import io
import re
from decimal import Decimal
from typing import Any

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.styles import Font  # type: ignore[import-untyped]
from openpyxl.worksheet.worksheet import Worksheet  # type: ignore[import-untyped]

MONEY_FORMAT = "#,##0.00"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_LONG_DIGITS = re.compile(r"\d{9,}")
_SHEET_BAD = re.compile(r"[\[\]\*\?/\:]")


def safe_text(value: object) -> str:
    """Text for a cell: long digit runs masked, formula starters neutralised."""
    text = _LONG_DIGITS.sub(lambda m: "••••" + m.group(0)[-4:], str(value))
    return "'" + text if text.startswith(_FORMULA_START) else text


def _sheet_name(title: str, used: set[str]) -> str:
    base = _SHEET_BAD.sub(" ", title)[:28].strip() or "Sheet"
    name, n = base, 2
    while name.lower() in used:
        name = f"{base[:25]} {n}"
        n += 1
    used.add(name.lower())
    return name


def _money(cell_value: str | None) -> Decimal | str:
    return Decimal(cell_value) if cell_value is not None else "Unknown"


def _stamp_rows(ws: Worksheet, report: dict[str, Any]) -> int:
    stamp = report["stamp"]
    params = report["params"]
    rows = [
        ("Generated at", stamp["generated_at"]),
        ("Data state", stamp["data_state"]),
        ("Period", f"{params['period']['start']} to {params['period']['end']}"),
        ("View", params["view"]),
        ("Incomplete", "yes" if stamp["incomplete"] else "no"),
        ("To date", "yes" if stamp["to_date"] else "no"),
        ("Content hash", stamp["result_hash"]),
    ]
    for r, (label, value) in enumerate(rows, start=2):
        ws.cell(row=r, column=1, value=safe_text(label)).font = Font(bold=True)
        ws.cell(row=r, column=2, value=safe_text(value))
    return len(rows) + 3


def render(report: dict[str, Any]) -> bytes:
    """`report` is the stored result with its params, stamp and checks (Generated.to_json())."""
    wb = Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    for statement in report["statements"]:
        ws = wb.create_sheet(_sheet_name(statement["title"], used))
        ws.cell(row=1, column=1, value=safe_text(statement["title"])).font = Font(
            bold=True, size=14
        )
        row = _stamp_rows(ws, report)
        for c, column in enumerate(statement["columns"], start=2):
            ws.cell(row=row, column=c, value=safe_text(column["label"])).font = Font(bold=True)
        row += 1
        for section in statement["sections"]:
            ws.cell(row=row, column=1, value=safe_text(section["label"])).font = Font(bold=True)
            row += 1
            for line in section["lines"]:
                ws.cell(row=row, column=1, value=safe_text("  " * line["level"] + line["label"]))
                for c, value in enumerate(line["values"], start=2):
                    cell = ws.cell(row=row, column=c, value=_money(value))
                    cell.number_format = MONEY_FORMAT
                row += 1
            ws.cell(row=row, column=1, value="Subtotal").font = Font(bold=True)
            for c, value in enumerate(section["subtotal"], start=2):
                cell = ws.cell(row=row, column=c, value=_money(value))
                cell.number_format = MONEY_FORMAT
                cell.font = Font(bold=True)
            row += 2
        for key, values in statement["totals"].items():
            ws.cell(row=row, column=1, value=safe_text(key.replace("_", " ").title())).font = Font(
                bold=True
            )
            for c, value in enumerate(values, start=2):
                cell = ws.cell(row=row, column=c, value=_money(value))
                cell.number_format = MONEY_FORMAT
            row += 1
        row += 1
        for note in statement["notes"]:
            ws.cell(
                row=row, column=1, value=safe_text(f"{note['severity'].title()}: {note['text']}")
            )
            row += 1
        ws.column_dimensions["A"].width = 48
    checks = wb.create_sheet(_sheet_name("Check", used))
    for c, head in enumerate(("Check", "Expected", "Actual", "Difference", "Result"), start=1):
        checks.cell(row=1, column=c, value=head).font = Font(bold=True)
    for r, check in enumerate(report["checks"], start=2):
        checks.cell(row=r, column=1, value=safe_text(check["name"]))
        for c, key in enumerate(("expected", "actual", "difference"), start=2):
            cell = checks.cell(row=r, column=c, value=_money(check[key]))
            cell.number_format = MONEY_FORMAT
        checks.cell(row=r, column=5, value="OK" if check["ok"] else "FAILED")
    checks.column_dimensions["A"].width = 36
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
