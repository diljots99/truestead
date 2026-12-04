"""The four built-in statement readers, on small synthetic statements (T033, T096, T070, T100).

Each fixture is a few lines of invented text in the layout the reader expects. The reader goes
through F03's engine (detection, then the hook), then the kind's gate and posting adapter."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pfm.ingestion.application import kinds
from pfm.ingestion.domain import engine
from pfm.ingestion.domain.layout import Layout, Line
from pfm.investments.application import wiring
from pfm.investments.infrastructure import readers
from pfm.investments.infrastructure.models import (
    HoldingDiscrepancy,
    InvestmentTransaction,
    TransactionCharge,
)
from pfm.investments.infrastructure.readers import statements

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "anonymised" / "f06" / "statements"
pytestmark = pytest.mark.django_db


def layout_of(name: str) -> Layout:
    rows = (FIXTURES / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    return Layout("pdf", tuple(Line(r, page=1) for r in rows), page_count=1)


def read(kind: str) -> Any:
    wiring.connect()
    return engine.run(readers.definition(kind), layout_of(kind))


def test_every_definition_is_valid_and_detects_its_own_statement_only():
    from pfm.ingestion.domain import reader_schema

    for kind in readers.PARSERS:
        definition = readers.definition(kind)
        reader_schema.validate(definition, builtin=True)
        for other in readers.PARSERS:
            assert engine.detects(definition, layout_of(other)) == (other == kind)


def test_cas_mf_reads_folios_schemes_and_every_transaction_type():
    out = read("cas_mf")
    assert out.problems == []
    sections = out.fields["sections"]
    assert [s["key"] for s in sections] == ["1/11", "1/11", "2/22"]
    equity = sections[0]
    assert (equity["opening"], equity["added"], equity["removed"], equity["closing"]) == (
        "0.000",
        "149.505",
        "20.000",
        "129.505",
    )
    assert equity["as_of"] == "2024-01-31" and equity["nav"] == "105.0000"
    assert equity["market_value"] == "13598.03" and equity["isin"] == "INF000A01011"
    by_type = [t["type"] for t in out.fields["transactions"]]
    assert by_type == [
        "purchase",
        "sip_instalment",
        "redemption",
        "dividend_reinvest",
        "dividend_payout",
        "switch_in",
        "switch_out",
    ]
    first = out.fields["transactions"][0]
    assert first["quantity"] == "100.000" and first["price"] == "100.0000"
    assert first["gross_amount"] == "10000.00" and first["stamp_duty"] == "0.50"
    payout = out.fields["transactions"][4]
    assert "quantity" not in payout and payout["gross_amount"] == "40.00"


def test_cas_mf_statement_gates_and_posts_once_with_stamp_duty_and_a_discrepancy(make_holding):
    wiring.connect()
    make_holding(display_name="Folio one", identifier="1000000001/11", identifier_kind="folio")
    make_holding(display_name="Folio two", identifier="1000000002/22", identifier_kind="folio")
    extraction = read("cas_mf")
    kind = kinds.get("cas_mf")
    assert kind is not None and kind.gate(extraction).passed
    kind.apply(extraction, uuid.uuid4())
    posted = InvestmentTransaction.objects.count()
    assert posted > 0
    kind.apply(extraction, uuid.uuid4())
    assert InvestmentTransaction.objects.count() == posted
    assert TransactionCharge.objects.filter(kind="stamp_duty", amount=Decimal("0.50")).count() == 1
    assert HoldingDiscrepancy.objects.exists()  # the statement's opening units were never entered


def test_cas_mf_tampered_closing_fails_the_gate_and_odd_lines_are_reported():
    out = read("cas_mf")
    out.fields["sections"][0]["closing"] = "130.505"
    assert not kinds.get("cas_mf").gate(out).passed
    parsed = statements.parse_cas_mf(
        [
            "Folio No: 5",
            "Sample ISIN: INF000A01011",
            "Opening Unit Balance: 1",
            "garbage line",
            "05-Jan-2024 Mystery 5.00",
        ]
    )
    assert len(parsed.problems) == 3  # two lines not understood, and no closing balance
    assert statements.parse_cas_mf(["", "stray text", "Opening Unit Balance: 1"]).sections == []


def test_cas_demat_reads_credits_debits_and_closing():
    out = read("cas_demat")
    assert out.problems == []
    first, second = out.fields["sections"]
    assert first["key"] == "1234" and first["closing"] == "120.000"
    assert (first["added"], first["removed"], first["as_of"]) == ("50.000", "30.000", "2024-01-31")
    assert second["closing"] == "10" and second["opening"] == "10"
    assert [t["type"] for t in out.fields["transactions"]] == ["purchase", "sale"]
    assert out.fields["transactions"][0]["reference"] == "TRF001"
    assert kinds.get("cas_demat").gate(out).passed
    parsed = statements.parse_cas_demat(["", "nonsense", "BO ID: 99", "Closing: 5"])
    assert parsed.sections == [] and parsed.problems == []
    odd = statements.parse_cas_demat(
        ["BO ID: 99", "Co ISIN: INE000A01010 Opening: 1", "bad", "01-Jan-2024 Credit 1"]
    )
    assert any("not understood" in p for p in odd.problems)
    assert any("No balances" in p for p in odd.problems)
    assert odd.transactions[0]["reference"] == "INE000A01010"
    undated = statements.parse_cas_demat(
        ["BO ID: 99", "Co ISIN: INE000A01010 Opening: 1", "Closing: 1"]
    )
    assert "as_of" not in undated.sections[0]


def test_epf_passbook_reads_the_money_balance_and_gates():
    out = read("epf_passbook")
    assert out.problems == []
    (section,) = out.fields["sections"]
    assert section["key"] == "1234"
    assert (section["opening"], section["contributions"], section["interest"]) == (
        "100000.00",
        "8000.00",
        "700.00",
    )
    assert (section["withdrawals"], section["closing"]) == ("2000.00", "106700.00")
    rows = out.fields["transactions"]
    assert [r["type"] for r in rows] == [
        "contribution_employee",
        "contribution_employer",
        "interest_credit",
        "withdrawal",
    ]
    assert rows[0]["trade_date"] == "2024-01-31" and rows[3]["trade_date"] == "2024-02-29"
    assert kinds.get("epf_passbook").gate(out).passed
    section["closing"] = "106701.00"
    assert not kinds.get("epf_passbook").gate(out).passed
    odd = statements.parse_epf_passbook(["", "x", "Member ID: A1", "junk"])
    assert any("not understood" in p for p in odd.problems)
    assert any("No balances" in p for p in odd.problems)


def test_nps_statement_reads_units_and_gates():
    out = read("nps_statement")
    assert out.problems == []
    (section,) = out.fields["sections"]
    assert section["key"] == "0001" and section["tier"] == "Tier I"
    assert (section["opening"], section["added"], section["removed"]) == (
        "100.0000",
        "50.0000",
        "10.0000",
    )
    assert section["closing"] == "140.0000" and section["decimals"] == 4
    assert [t["type"] for t in out.fields["transactions"]] == ["purchase", "redemption"]
    assert kinds.get("nps_statement").gate(out).passed
    odd = statements.parse_nps_statement(
        ["", "x", "PRAN: 1", "Tier I Scheme Opening Units: 1", "?"]
    )
    assert any("not understood" in p for p in odd.problems)
    assert any("No balances" in p for p in odd.problems)
    closing_only = statements.parse_nps_statement(
        ["PRAN: 1", "Tier II Scheme G Opening Units: 1", "Closing Units: 1"]
    )
    assert "as_of" not in closing_only.sections[0]


def test_helpers_read_exact_numbers_and_dates():
    assert statements.number("(1,234.50)") == Decimal("-1234.50")
    assert statements.number("-5") == Decimal(-5)
    assert statements.day("02-JAN-2024").isoformat() == "2024-01-02"
    assert statements.last4("12-34/5678") == "5678"
