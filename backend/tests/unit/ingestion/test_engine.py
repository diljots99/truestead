from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.ingestion.domain import engine, gate, reader_schema
from tests.unit.ingestion.samples import gen, layout_for


@pytest.mark.parametrize("key", list(gen.FORMATS))
def test_every_synthetic_format_reads_and_passes_the_gate(key: str) -> None:
    st = gen.statement(key)
    definition = gen.definition(key)
    reader_schema.validate(definition, builtin=True)
    layout = layout_for(st)
    assert engine.detects(definition, layout)
    out = engine.run(definition, layout)
    assert out.problems == []
    assert len(out.lines) == len(st.rows)
    assert out.fields["period_start"] == st.start and out.fields["period_end"] == st.end
    assert out.fields["account_last4"] == "1234"
    owed = definition["statement_type"] == "credit_card"
    lines = [gate.GateLine(r.ordinal, r.date, r.amount, r.direction) for r in out.lines]
    for ln, row in zip(out.lines, st.rows, strict=True):
        assert ln.amount == (row["txn"].debit or row["txn"].credit)
    result = gate.run(
        statement_type=definition["statement_type"],
        opening=out.fields.get("opening_balance"),
        closing=out.fields.get("closing_balance"),
        previous=out.fields.get("previous_balance"),
        total_due=out.fields.get("total_amount_due"),
        lines=[
            gate.GateLine(r.ordinal, r.date, r.amount, r.direction, None if owed else r.balance)
            for r in out.lines
        ],
    )
    assert result.passed, result
    assert lines


def test_other_institution_is_not_detected() -> None:
    layout = layout_for(gen.statement("hdfc.bank_account.pdf"))
    assert not engine.detects(gen.definition("sbi.bank_account.pdf"), layout)


def test_same_input_same_output() -> None:
    key = "icici.bank_account.pdf"
    layout = layout_for(gen.statement(key))
    a = engine.run(gen.definition(key), layout)
    b = engine.run(gen.definition(key), layout)
    assert a == b


def test_multi_page_statement_reads_every_line() -> None:
    key = "union.bank_account.pdf"
    st = gen.statement(key)
    for _ in range(3):  # 8 lines per copy: force several pages
        st.txns.extend(gen.sample_txns(dt.date(2026, 10, 1)))
    st2 = gen.Statement(key, st.txns, st.opening, st.start, st.end)
    out = engine.run(gen.definition(key), layout_for(st2))
    assert len(out.lines) == len(st2.rows) == 32
    assert out.problems == []


def test_parse_date_ambiguity() -> None:
    assert engine.parse_date("03/04/2026", ["DD/MM/YYYY"]) == (dt.date(2026, 4, 3), False)
    assert engine.parse_date("03/04/2026", ["DD/MM/YYYY", "MM/DD/YYYY"]) == (None, True)
    assert engine.parse_date("13/04/2026", ["DD/MM/YYYY", "MM/DD/YYYY"]) == (
        dt.date(2026, 4, 13),
        False,
    )
    assert engine.parse_date("5 Sept 26", ["DD MMM YY"]) == (dt.date(2026, 9, 5), False)
    assert engine.parse_date("31/02/2026", ["DD/MM/YYYY"]) == (None, False)
    assert engine.parse_date("xx", ["DD/MM/YYYY"]) == (None, False)


def test_parse_amount_conventions() -> None:
    conv = {"thousands": ",", "decimal": ".", "negative": "minus"}
    assert engine.parse_amount("1,23,456.50", conv) == (Decimal("123456.50"), None)
    assert engine.parse_amount("(10.00)", conv) == (Decimal("10.00"), "minus")
    assert engine.parse_amount("Rs. 5.25 Cr", conv) == (Decimal("5.25"), "credit")
    assert engine.parse_amount("7.00 Dr", conv) == (Decimal("7.00"), "debit")
    assert engine.parse_amount("-3", conv) == (Decimal("3"), "minus")
    assert engine.parse_amount("abc", conv) is None
    assert engine.parse_amount("", conv) is None
    eu = {"thousands": ".", "decimal": ",", "negative": "minus"}
    assert engine.parse_amount("1.234,56", eu) == (Decimal("1234.56"), None)
    assert engine.signed_balance("5.00 Dr", conv, owed_positive=False) == Decimal("-5.00")
    assert engine.signed_balance("5.00 Cr", conv, owed_positive=True) == Decimal("-5.00")
    assert engine.signed_balance("5.00 Dr", conv, owed_positive=True) == Decimal("5.00")
    assert engine.signed_balance("-5.00", conv, owed_positive=False) == Decimal("-5.00")
    assert engine.signed_balance("zz", conv, owed_positive=False) is None


def test_unread_row_is_reported_not_dropped() -> None:
    from pfm.ingestion.domain.layout import Layout, Line

    definition = gen.definition("slice.credit_card.pdf")
    lines = [
        Line("SLICE CARD STATEMENT", page=1),
        Line("Transaction details", page=1),
        Line("01/10/2026 SHOP 10.00 Dr", page=1),
        Line("02/10/2026 MYSTERY ROW WITHOUT AMOUNT", page=1),
        Line("Total Amount Due: 10.00", page=1),
    ]
    out = engine.run(definition, Layout("pdf", tuple(lines)))
    assert len(out.lines) == 1
    assert any(p.startswith("unread_line") for p in out.problems)


def test_sheet_reader_and_direction_inference() -> None:
    from pfm.ingestion.domain.layout import layout_from_rows

    definition = gen.sheet_definition()
    definition["table"]["sheet"]["headers"] = {
        "date": "Txn Date",
        "description": "Description",
        "amount": "Amount",
        "balance": "Balance",
    }
    rows = [
        ["Txn Date", "Description", "Amount", "Balance"],
        ["01/10/2026", "A", "100.00", "900.00"],
        ["02/10/2026", "B", "50.00", "950.00"],
        ["03/10/2026", "C", "50.00", ""],
    ]
    definition["fields"] = {}
    out = engine.run(definition, layout_from_rows(rows))
    # opening unknown: nothing to infer the first direction from
    assert out.lines[0].direction is None
    assert any(p.startswith("direction_unknown") for p in out.problems)
    definition["fields"] = {"opening_balance": {"pattern": "(?P<value>x)", "type": "amount"}}
    out = engine.run(definition, layout_from_rows(rows))
    assert [r.sheet_row for r in out.lines] == [2, 3, 4]


def test_missing_sheet_header() -> None:
    from pfm.ingestion.domain.layout import layout_from_rows

    far = gen.sheet_definition()
    far["table"]["sheet"]["header_row"] = 5
    out = engine.run(far, layout_from_rows([["Other", "x"]]))
    assert out.problems == ["header_row_missing"]
    out = engine.run(gen.sheet_definition(), layout_from_rows([["a", "b"]]))
    assert "header_date_missing" in out.problems
