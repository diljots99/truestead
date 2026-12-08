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


# ---------------------------------------------------------------- helpers for word layouts


def words_layout(pages: list[list[tuple[float, list[tuple[float, str]]]]]) -> Layout:
    """Pages of (y, [(x, text), ...]) rows into a PDF layout with word positions."""
    from pfm.ingestion.domain.layout import Word, layout_from_words

    words = [
        Word(text, x, y, x + 0.04, y + 0.006, number)
        for number, page in enumerate(pages, start=1)
        for y, cells in page
        for x, text in cells
    ]
    return layout_from_words(words, len(pages))


# ---------------------------------------------------------------- sheets from other banks


def sheet(rows: list[list[str]]) -> Layout:
    return layout_from_rows(rows)


def test_idfc_first_savings_sheet() -> None:
    top = [[""] * 7 for _ in range(21)]
    top[0][0] = "STATEMENT OF ACCOUNT"
    top[2][:2] = ["ACCOUNT NUMBER", "100000000001"]
    top[3][:2] = ["STATEMENT PERIOD", "01-Apr-2026 TO 30-Apr-2026"]
    top[10][4:6] = ["ACCOUNT OPENING DATE", "2020-01-01"]
    top[8][4:6] = ["IFSC", "IDFB0000000"]
    top[16][:4] = ["Opening Balance", "Total Debit", "Total Credit", "Closing Balance"]
    top[17][:4] = ["100.0", "30.0000000001", "50.0", "120.0"]
    head = ["Transaction Date", "Value Date", "Particulars", "Cheque No.", "Debit", "Credit"]
    rows = [
        *top,
        [*head, "Balance"],
        ["02-Apr-2026", "02-Apr-2026", "UPI/DR/1/SHOP/Y", "", "30.0", "", "70.0"],
        ["03-Apr-2026", "03-Apr-2026", "UPI/CR/2/PAY/Y", "", "", "50.0", "120.0"],
        ["", "Total", "", "", "30.0000000001", "50.0", ""],
        ["", "Total number of Debits", "1.0"],
    ]
    out, result = run_reader("idfcfirst.savings.sheet", sheet(rows))
    assert result.passed
    assert out.fields["opening_balance"] == D("100.0")
    assert out.fields["closing_balance"] == D("120.0")
    assert out.fields["account_last4"] == "0001"
    assert len(out.lines) == 2


def test_slice_savings_sheet_fills_period_and_balances_from_its_lines() -> None:
    rows = [
        ["Customer ID", "1", "", "Account", "SAVINGS"],
        ["Phone", "x", "", "A/C Number", "300000000003"],
    ]
    rows += [["Email", "x", "", "IFSC", "NESF0000000"]] + [[""] * 7 for _ in range(5)]
    rows.append(["DATE", "DETAILS", "REF NO.", "TRANSACTION TYPE", "DEBIT", "CREDIT", "BALANCE"])
    rows.append(["02 Jun '25", "UPI Credit", "1", "CREDIT", "", "500", "500"])
    rows.append(["05 Jun '25", "UPI Debit", "2", "DEBIT", "120.5", "", "379.5"])
    out, result = run_reader("slice.savings.sheet", sheet(rows))
    assert result.passed
    assert out.fields["period_start"] == dt.date(2025, 6, 2)
    assert out.fields["period_end"] == dt.date(2025, 6, 5)
    assert out.fields["opening_balance"] == D("0")
    assert out.fields["closing_balance"] == D("379.5")


def test_period_from_lines_keeps_a_printed_period_and_ignores_empty_statements() -> None:
    out = engine.Extraction("k", lines=[_line("1", "credit", "1")])
    out.fields["period_start"] = dt.date(2020, 1, 1)
    hooks.period_from_lines({}, Layout("sheet", ()), out)
    assert out.fields["period_start"] == dt.date(2020, 1, 1)
    assert out.fields["period_end"] == dt.date(2026, 1, 1)
    nothing = engine.Extraction("k")
    hooks.period_from_lines({}, Layout("sheet", ()), nothing)
    assert "period_start" not in nothing.fields


def test_sbi_savings_sheet_reads_brought_forward_and_closing() -> None:
    rows = [["Mr Test", "State Bank of India"]]
    rows += [["Clear Balance  :  100.00CR", "Branch Code  :  00001"]]
    rows += [["", "CIF Number  :  1"], ["", "Account Number  :  400000000004"]]
    rows += [["", "IFSC Code  :  SBIN0000001"]]
    rows += [["Statement From  :  01-01-2026  to  31-01-2026"]]
    rows += [["Date", "Details", "Ref No/Cheque No", "Debit", "Credit", "Balance"]]
    rows += [["02/01/2026", "DEP TFR  INB", "", "", "200.00", "200.00"]]
    rows += [["03/01/2026", "WDL TFR  INB", "", "100.00", "", "100.00"]]
    rows += [["Statement Summary : 31-01-2026"]]
    rows += [
        [
            "Brought Forward",
            "Dr Count",
            "Cr Count",
            "Total Debits",
            "Total Credits",
            "Closing Balance",
        ]
    ]
    rows += [["0.00", "1", "1", "100.00", "200.00", "100.00CR"]]
    rows = [r + [""] * (6 - len(r)) for r in rows]
    rows = [[""] * 6 for _ in range(0)] + rows
    # the real export puts the column titles on row 18
    padded = rows[:6] + [[""] * 6 for _ in range(18 - 1 - 6)] + rows[6:]
    out, result = run_reader("sbi.savings.sheet", sheet(padded))
    assert result.passed
    assert out.fields["opening_balance"] == D("0.00")
    assert out.fields["closing_balance"] == D("100.00")
    assert out.fields["period_end"] == dt.date(2026, 1, 31)
    assert out.fields["account_last4"] == "0004"


# ---------------------------------------------------------------- SBI Card (PDF text lines)


def sbi_card_lines(previous: str, total: str, rows: list[str]) -> Layout:
    return text_layout(
        [
            [
                "GSTIN of SBI Card : 00AAAAA0000A0ZV Stmt/Debit Note/Credit Note/Tax Invoice",
                "ACCOUNT SUMMARY",
                "Previous Balance Reversals & other Purchases & Other Fee, Taxes & Outstanding",
                f"{previous} 0.00 250.50 0.00 {total}",
                "Credit Limit ( ` ) Cash Limit ( ` ) (as part of credit limit) Statement Date",
                "10,000.00 500.00 07 Feb 2026",
                "Date Transaction Details Amount ( ` )",
                "for Statement Period: 08 Jan 26 to 07 Feb 26",
                *rows,
                "Transactions highlighted in grey color, if any, do not form part of Purchases",
                "SHOP & SMILE SUMMARY",
            ]
        ]
    )


def test_sbi_card_reads_lines_undated_charges_and_rounds_to_the_rupee() -> None:
    layout = sbi_card_lines(
        "100.00",
        "269.00",
        [
            "09 Jan 26 PAYMENT RECEIVED 100000000000ABC 100.00 C",
            "10 Jan 26 SHOP ONE CITY 250.50 D",
            "IGST DB @ 18.00% 18.00 D",
            "11 Jan 26 FP EMI 1/3(EXCL TAX 5.00) 90.00 M",
        ],
    )
    out, result = run_reader("sbicard.statement.pdf", layout)
    assert result.passed
    assert out.fields["period_start"] == dt.date(2026, 1, 8)
    assert out.fields["statement_date"] == dt.date(2026, 2, 7)
    assert [(ln.date, ln.direction, ln.amount) for ln in out.lines] == [
        (dt.date(2026, 1, 9), "credit", D("100.00")),
        (dt.date(2026, 1, 10), "debit", D("250.50")),
        (dt.date(2026, 1, 10), "debit", D("18.00")),
        (dt.date(2026, 2, 7), "debit", D("0.50")),
    ]
    assert out.lines[-1].narration == "Rounding to the whole rupee"


def test_sbi_card_credit_balances_and_a_rounding_credit() -> None:
    layout = sbi_card_lines("10.00 CR", "29.00", ["10 Jan 26 SHOP TWO 39.30 D"])
    out, result = run_reader("sbicard.statement.pdf", layout)
    assert result.passed
    assert out.fields["previous_balance"] == D("-10.00")
    assert (out.lines[-1].direction, out.lines[-1].amount) == ("credit", D("0.30"))


def test_rupee_rounding_leaves_a_real_difference_to_the_gate() -> None:
    layout = sbi_card_lines("100.00", "400.00", ["10 Jan 26 SHOP ONE CITY 250.50 D"])
    reader = readers.builtin_by_key("sbicard.statement.pdf")
    assert reader is not None
    out = engine.run(reader.definition, layout)
    assert len(out.lines) == 1  # 350.50 against 400.00 is not rounding


def test_rupee_rounding_needs_both_balances_and_readable_amounts() -> None:
    out = engine.Extraction("k", lines=[_line("5", "debit", None)])
    hooks.rupee_rounding({}, Layout("pdf", ()), out)
    assert len(out.lines) == 1
    out.fields.update(previous_balance=D("0"), total_amount_due=D("5.00"))
    hooks.rupee_rounding({}, Layout("pdf", ()), out)
    assert len(out.lines) == 1  # exact: nothing to add
    unreadable = engine.Extraction(
        "k", fields={"previous_balance": D("0"), "total_amount_due": D("1")}
    )
    unreadable.lines.append(engine.ParsedLine(1, None, False, "x", None, None))
    hooks.rupee_rounding({}, Layout("pdf", ()), unreadable)
    assert len(unreadable.lines) == 1


# ---------------------------------------------------------------- Union Bank (PDF columns)


def union_head() -> list[tuple[float, list[tuple[float, str]]]]:
    return [
        (0.20, [(0.06, "Statement"), (0.13, "Details")]),
        (0.22, [(0.06, "Account"), (0.13, "Number"), (0.26, "500000000005")]),
        (0.24, [(0.06, "IFSC"), (0.26, "UBIN0000000")]),
        (
            0.26,
            [
                (0.06, "Statement"),
                (0.13, "Period"),
                (0.26, "01-01-2026"),
                (0.34, "to"),
                (0.38, "31-01-2026"),
            ],
        ),
        (0.30, [(0.06, "Date"), (0.15, "Remarks"), (0.86, "Balance( )")]),
        (0.31, [(0.17, "Id"), (0.63, "Amount( )"), (0.75, "Amount( )")]),
    ]


def test_union_savings_narration_above_and_below_a_row_joins_that_row() -> None:
    page = [
        *union_head(),
        (0.350, [(0.27, "UPIAB/1/CR/SENDER")]),
        (0.357, [(0.04, "01-01-2026"), (0.15, "S1"), (0.75, "50.00(Cr)"), (0.87, "150.00(Cr)")]),
        (0.364, [(0.27, "/sender@pay")]),
        (0.390, [(0.27, "UPIAR/2/DR/SHOP")]),
        (0.397, [(0.04, "02-01-2026"), (0.15, "S2"), (0.64, "20.50(Dr)"), (0.87, "129.50(Cr)")]),
    ]
    out, result = run_reader("union.savings.pdf", words_layout([page]))
    assert result.passed
    assert out.fields["opening_balance"] == D("100.00")
    assert [ln.narration for ln in out.lines] == [
        "UPIAB/1/CR/SENDER /sender@pay",
        "UPIAR/2/DR/SHOP",
    ]
    assert out.fields["account_last4"] == "0005"


def test_union_savings_older_statement_with_a_date_wrapped_over_two_lines() -> None:
    page = [
        *union_head(),
        (0.350, [(0.06, "01-01-"), (0.27, "TOP")]),
        (0.357, [(0.14, "S1"), (0.75, "50.00(Cr)"), (0.87, "150.00(Cr)")]),
        (0.364, [(0.06, "2026"), (0.27, "tail")]),
        (0.390, [(0.06, "02-01-")]),
        (0.397, [(0.14, "AA2"), (0.64, "20.50(Dr)"), (0.87, "129.50(Cr)")]),
        (0.404, [(0.06, "2026")]),
    ]
    out, result = run_reader("union.savings_wrapped.pdf", words_layout([page]))
    assert result.passed
    assert [ln.date for ln in out.lines] == [dt.date(2026, 1, 1), dt.date(2026, 1, 2)]
    assert out.lines[0].narration == "TOP tail"
    modern = readers.builtin_by_key("union.savings.pdf")
    assert modern is not None
    assert not engine.detects(modern.definition, words_layout([page]))


def test_anchored_rows_report_a_piece_that_has_no_row_on_its_page() -> None:
    page = [*union_head(), (0.35, [(0.27, "stray text")])]
    reader = readers.builtin_by_key("union.savings.pdf")
    assert reader is not None
    out = engine.run(reader.definition, words_layout([page]))
    assert any(p.startswith("unread_line") for p in out.problems)
    quiet = engine.run(reader.definition, words_layout([[*union_head(), (0.35, [(0.9, "x")])]]))
    assert quiet.problems == []


def test_amounts_may_carry_dr_or_cr_in_brackets() -> None:
    conv = {"thousands": ",", "decimal": "."}
    assert engine.parse_amount("1,200.50(Dr)", conv) == (D("1200.50"), "debit")
    assert engine.parse_amount("5.00(cr)", conv) == (D("5.00"), "credit")


def test_anchored_rows_skip_lines_without_words_and_report_an_unreadable_date() -> None:
    reader = readers.builtin_by_key("union.savings.pdf")
    assert reader is not None
    page = [
        *union_head(),
        (0.35, [(0.04, "99-99-2026"), (0.15, "S1"), (0.75, "50.00(Cr)"), (0.87, "150.00(Cr)")]),
    ]
    layout = words_layout([page])
    plain = Line(text="a line the layout gave no words for", page=1)
    layout = Layout("pdf", (*layout.lines[:6], plain, *layout.lines[6:]), page_count=1)
    out = engine.run(reader.definition, layout)
    assert [p.split(":")[0] for p in out.problems] == ["unreadable_date"]


def test_period_from_lines_fills_only_the_missing_end() -> None:
    out = engine.Extraction("k", lines=[_line("1", "credit", "1")])
    out.fields["period_end"] = dt.date(2027, 1, 1)
    hooks.period_from_lines({}, Layout("sheet", ()), out)
    assert out.fields["period_start"] == dt.date(2026, 1, 1)
    assert out.fields["period_end"] == dt.date(2027, 1, 1)


# ---------------------------------------------------------------- overprints and direction rules


def test_overprinted_words_are_read_once_and_a_figure_beats_a_scrambled_word() -> None:
    from pfm.ingestion.application.layouts import without_overprints
    from pfm.ingestion.domain.layout import Word

    def word(text: str, x: float, y: float = 0.5, page: int = 1) -> Word:
        return Word(text, x, y, x + 0.04, y + 0.006, page)

    words = [
        word("Total", 0.10),
        word("Total", 0.1001),  # the same word printed twice a hair apart
        word("xQzv", 0.30),  # a scrambled anti-copy word...
        word("1,250.00", 0.3001),  # ...with the figure printed over it
        word("5,500.00", 0.60),
        word("Qzxv", 0.6001),  # a scrambled word over a figure gives way to the figure
        word("Total", 0.10, page=2),  # the same place on another page is another word
        word("Total", 0.20),  # the same text further along is another word
        word("12.00", 0.80),
        word("34.00", 0.8001),  # two different figures: the first is kept
    ]
    kept = [w.text for w in without_overprints(words)]
    assert kept == ["Total", "1,250.00", "5,500.00", "Total", "Total", "12.00"]


def test_a_flag_cell_a_narration_and_a_default_decide_the_direction_of_one_amount() -> None:
    conv: dict[str, Any] = {
        "date_formats": ["DD/MM/YYYY"],
        "balance_sign": "owed_positive",
        "amount": {
            "thousands": ",",
            "decimal": ".",
            "credit_flag": r"^-",
            "default_direction": "debit",
        },
    }
    definition = {"conventions": conv}
    where = Line(text="x")

    def direction(**parts: str) -> str | None:
        row, problems = engine._row(
            definition, {"date": "01/02/2026", "amount": "5.00", **parts}, where
        )
        assert problems == []
        return row.direction

    assert direction() == "debit"
    assert direction(drcr="-3.00") == "credit"
    assert direction(drcr="3.00") == "debit"
    conv["amount"]["credit_narration"] = "Cashback"
    assert direction(narration="Bank Cashback") == "credit"
    assert direction(narration="Shop") == "debit"
    del conv["amount"]["default_direction"]
    assert direction(narration="Shop") is None


# ---------------------------------------------------------------- ICICI card CSV, OneCard PDF


def test_icici_card_csv_reads_debits_and_credits_between_the_markers() -> None:
    head = [
        "Date",
        "Sr.No.",
        "Transaction Details",
        "Reward Point Header",
        "Intl.#",
        "Amount(in Rs)",
        "BillingAmountSign",
    ]
    rows = [
        ["Accountno:", "4999XXXXXXXX9999"],
        ["Transaction Details:"],
        ["Card holder"],
        [""],
        ["Statement"],
        [""],
        head,
        ["4999XXXXXXXX9999"],
        ["05/01/2026", "1001", "SHOP ONE", "0", "0", "1,250.50", ""],
        ["09/01/2026", "1002", "PAYMENT RECEIVED", "0", "0", "1,000.00", "CR"],
        ["12/01/2026", "1003", "SHOP TWO", "0", "0", "99.50", ""],
        ["12/01/2026", "1004", "A REVERSED HOLD", "0", "0", "0.00", "CR"],
        ["12/01/2026", "1005", "ANOTHER ZERO", "0", "0", "0.00", ""],
        ["EMI Details:"],
        ["99/99/9999", "1", "NOT A ROW", "0", "0", "1.00", ""],
    ]
    reader = readers.builtin_by_key("icici.card.sheet")
    assert reader is not None
    reader_schema.validate(reader.definition, builtin=True)
    layout = layout_from_rows(rows)
    assert engine.detects(reader.definition, layout)
    out = engine.run(reader.definition, layout)
    assert out.problems == []
    assert [(ln.date, ln.amount, ln.direction) for ln in out.lines] == [
        (dt.date(2026, 1, 5), D("1250.50"), "debit"),
        (dt.date(2026, 1, 9), D("1000.00"), "credit"),
        (dt.date(2026, 1, 12), D("99.50"), "debit"),
    ]
    assert out.fields["period_start"] == dt.date(2026, 1, 5)
    assert out.fields["period_end"] == dt.date(2026, 1, 12)


def onecard_page() -> list[tuple[float, list[tuple[float, str]]]]:
    def row(y: float, day: str, narration: str, amount: str, points: str = "") -> Any:
        cells = [(0.05, day.split()[0]), (0.08, day.split()[1])]
        cells += [(0.12 + 0.05 * i, w) for i, w in enumerate(narration.split())]
        if points:
            cells.append((0.70, points))
        cells.append((0.85, amount))
        return (y, cells)

    return [
        (
            0.05,
            [
                (0.05, "Federal"),
                (0.10, "Bank"),
                (0.15, "One"),
                (0.20, "Credit"),
                (0.25, "Card"),
                (0.30, "Statement"),
                (0.35, "(14"),
                (0.38, "Apr"),
                (0.41, "2026"),
                (0.44, "-"),
                (0.46, "13"),
                (0.48, "May"),
                (0.50, "2026)"),
            ],
        ),
        (0.08, [(0.05, "SUMMARY"), (0.15, "STATEMENT"), (0.25, "ILLUSTRATION")]),
        (0.10, [(0.05, "Opening"), (0.15, "Balance"), (0.85, "100.00")]),
        (0.12, [(0.05, "Total"), (0.15, "Amount"), (0.25, "Due"), (0.85, "440.00")]),
        (0.15, [(0.05, "TRANSACTION"), (0.20, "HISTORY")]),
        (0.18, [(0.05, "Transaction"), (0.20, "Reward")]),
        (0.19, [(0.05, "Date"), (0.10, "Merchant"), (0.20, "Name"), (0.85, "Amount")]),
        (0.20, [(0.05, "Type"), (0.70, "Points")]),
        row(0.22, "14 Apr", "Paid Via UPI Repayments", "100.00"),
        row(0.24, "19 Apr", "Cafe Food POS Town", "50.00", "0.50"),
        row(0.26, "20 Apr", "Shop Returns POS Town", "20.00", "-5.00"),
        row(0.28, "21 Apr", "Fuel Co Fuel POS", "3.00"),
        row(0.30, "22 Apr", "Bank Cashback Cashback Town", "7.00"),
        row(0.32, "23 Apr", "Gadget Shop Electronics TOKEN", "1,000.00", "10.00"),
        row(0.34, "23 Apr", "Gadget Emi Electronics EMI Principal = 1,000.00", "1,000.00"),
        row(
            0.36,
            "24 Apr",
            "Shop Emi Foreclosure EMI Principal = 400.00 Foreclosure Fee = 20.00",
            "420.00",
        ),
        (0.40, [(0.05, "EMI"), (0.10, "SUMMARY")]),
    ]


def test_onecard_reads_refunds_cashback_conversions_and_foreclosures_by_their_rules() -> None:
    out, result = run_reader("onecard.statement.pdf", words_layout([onecard_page()]))
    assert [(ln.amount, ln.direction) for ln in out.lines] == [
        (D("100.00"), "credit"),
        (D("50.00"), "debit"),
        (D("20.00"), "credit"),  # negative points: a refund
        (D("3.00"), "credit"),  # the fuel surcharge waiver
        (D("7.00"), "credit"),
        (D("1000.00"), "debit"),
        (D("1000.00"), "credit"),  # the purchase turned into an EMI
        (D("420.00"), "debit"),  # a foreclosure charge is not a conversion
    ]
    assert result.passed
