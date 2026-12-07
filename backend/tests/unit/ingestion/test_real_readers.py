"""The readers built from the owner's own statement layouts, run over invented layouts.

No real data: every name, number and amount here is made up. Each reader is checked for what it
must do on a statement shaped like the real one: detect it, read the header values, read every
line exactly and pass the verification gate.
"""

from __future__ import annotations

import datetime as dt
import io
import zipfile
from decimal import Decimal
from typing import Any

from pfm.documents.application import layout as vault_layout
from pfm.ingestion.application import readers
from pfm.ingestion.domain import engine, gate, hooks, reader_schema
from pfm.ingestion.domain.layout import Layout, Line, layout_from_rows
from pfm.ingestion.infrastructure import registration

registration.register_builtins()

D = Decimal


def text_layout(pages: list[list[str]]) -> Layout:
    lines = tuple(Line(text=t, page=n) for n, page in enumerate(pages, start=1) for t in page)
    return Layout(kind="pdf", lines=lines, page_count=len(pages))


def run_reader(key: str, layout: Layout) -> tuple[engine.Extraction, gate.GateResult]:
    reader = readers.builtin_by_key(key)
    assert reader is not None
    reader_schema.validate(reader.definition, builtin=True)
    assert engine.detects(reader.definition, layout)
    out = engine.run(reader.definition, layout)
    assert out.problems == []
    f = out.fields
    is_card = reader.definition["statement_type"] == "credit_card"
    owed = is_card
    result = gate.run(
        statement_type=reader.definition["statement_type"],
        opening=f.get("opening_balance"),
        closing=f.get("closing_balance"),
        previous=f.get("previous_balance"),
        total_due=f.get("total_amount_due"),
        lines=[
            gate.GateLine(r.ordinal, r.date, r.amount or D(0), r.direction or "", r.balance)
            for r in out.lines
        ],
    )
    assert owed == is_card
    return out, result


# ---------------------------------------------------------------- engine additions


def test_a_date_without_a_year_takes_the_latest_year_not_after_the_reference() -> None:
    ref = dt.date(2026, 1, 10)
    assert engine.parse_date("28 Dec", ["DD MMM"], ref) == (dt.date(2025, 12, 28), False)
    assert engine.parse_date("05 Jan", ["DD MMM"], ref) == (dt.date(2026, 1, 5), False)
    assert engine.parse_date("29 Feb", ["DD MMM"], dt.date(2026, 3, 1)) == (None, False)
    assert engine.parse_date("30 Feb", ["DD MMM"], ref) == (None, False)
    assert engine.parse_date("05 Jan", ["DD MMM"], None) == (None, False)
    assert engine.parse_date("05 Xyz", ["DD MMM"], ref) == (None, False)


def test_a_value_pattern_reads_one_cell_of_the_line_below_the_label() -> None:
    layout = layout_from_rows([["Opening", "Closing"], ["10.50", "99.25"]])
    definition = {"conventions": {"date_formats": ["DD/MM/YYYY"], "amount": SEP_AMOUNT}}
    spec: dict[str, Any] = {
        "pattern": "^Opening Closing$",
        "type": "amount",
        "next_line": True,
        "value_pattern": r"^[\d.]+ (?P<value>[\d.]+)$",
    }
    assert engine.read_field(spec, layout, definition) == D("99.25")
    spec["value_pattern"] = r"^(?P<value>x)$"
    assert engine.read_field(spec, layout, definition) is None
    last_label = layout_from_rows([["Opening", "Closing"]])
    assert engine.read_field(spec, last_label, definition) is None


SEP_AMOUNT = {"thousands": ",", "decimal": ".", "negative": "separate_columns"}


# ---------------------------------------------------------------- hooks


def _line(amount: str, direction: str | None, balance: str | None) -> engine.ParsedLine:
    return engine.ParsedLine(
        1, dt.date(2026, 1, 1), False, "x", D(amount), direction, D(balance) if balance else None
    )


def test_chain_balances_fills_in_opening_and_closing_from_the_running_balance() -> None:
    out = engine.Extraction("k", lines=[_line("40", "debit", "60"), _line("15", "credit", "75")])
    hooks.chain_balances({}, Layout("sheet", ()), out)
    assert out.fields["opening_balance"] == D("100")
    assert out.fields["closing_balance"] == D("75")


def test_chain_balances_keeps_printed_values_and_skips_unsure_statements() -> None:
    out = engine.Extraction("k", lines=[_line("40", "credit", "140")])
    out.fields.update(opening_balance=D("100"), closing_balance=D("140"))
    hooks.chain_balances({}, Layout("sheet", ()), out)
    assert (out.fields["opening_balance"], out.fields["closing_balance"]) == (D("100"), D("140"))
    for lines in ([], [_line("1", "credit", None)], [_line("1", None, "5")]):
        empty = engine.Extraction("k", lines=list(lines))
        hooks.chain_balances({}, Layout("sheet", ()), empty)
        assert "opening_balance" not in empty.fields


def test_registration_adds_the_hooks() -> None:
    registration.register_builtins()
    assert engine.HOOKS["chain_balances"] is hooks.chain_balances


# ---------------------------------------------------------------- the vault's xlsx layout


def test_a_workbook_with_a_wrong_stored_size_still_gives_every_row() -> None:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    for i in range(1, 6):
        sheet.append([f"row {i}", i])
    raw = io.BytesIO()
    book.save(raw)
    shrunk = io.BytesIO()
    with zipfile.ZipFile(raw) as src, zipfile.ZipFile(shrunk, "w") as dst:
        for item in src.infolist():
            body = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                body = body.replace(b'<dimension ref="A1:B5"/>', b'<dimension ref="A1"/>')
            dst.writestr(item, body)
    laid_out = vault_layout.layout_of_bytes(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", shrunk.getvalue()
    )
    assert len(laid_out.rows) == 5


# ---------------------------------------------------------------- ICICI Bank savings (sheet)


def icici_layout() -> Layout:
    """The export keeps its column titles on row 13, with a legend below the lines."""
    blank = [""] * 9
    cells = [list(blank) for _ in range(12)]
    cells[1][1] = "DETAILED STATEMENT"
    cells[3][1:4] = ["Account Number", "", "123456789012 ( INR )  - TEST HOLDER"]
    cells[4][1:6] = ["Transaction Date from", "", "01,01,2026", "to", "31,01,2026"]
    title = ["S No.", "Value Date", "Transaction Date", "Cheque Number", "Transaction Remarks"]
    title += ["Withdrawal Amount(INR)", "Deposit Amount(INR)", "Balance(INR)"]
    cells.append(["", *title])
    cells.append(["", "1", "02,01,2026", "02,01,2026", "", "UPI/1/a", "100.50", "0.00", "899.50"])
    cells.append(
        ["", "2", "03,01,2026", "03,01,2026", "", "SALARY", "0.00", "2,000.00", "2,899.50"]
    )
    cells.append(["", "Legend", "", "", "", "", "", "", ""])
    return layout_from_rows(cells)


def test_icici_savings_sheet_reads_and_passes_the_chain() -> None:
    layout = icici_layout()
    out, result = run_reader("icici.savings.sheet", layout)
    assert result.passed
    assert out.fields["account_last4"] == "9012"
    assert out.fields["period_start"] == dt.date(2026, 1, 1)
    assert out.fields["opening_balance"] == D("1000.00")
    assert out.fields["closing_balance"] == D("2899.50")
    assert [(ln.direction, ln.amount) for ln in out.lines] == [
        ("debit", D("100.50")),
        ("credit", D("2000.00")),
    ]
