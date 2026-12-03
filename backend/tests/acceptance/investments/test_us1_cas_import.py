"""Quickstart scenario 1 on a five-folio statement, with the tamper case (T036), and the rule that
an AI-read statement goes through the same unit gate before anything posts (T038, FR-005a).

The reader that turns a PDF into this extraction is not built (it needs a real statement); the
gate and the posting adapter are, and they work on any reader's output."""

from __future__ import annotations

import uuid

import pytest

from pfm.ingestion.application import kinds
from pfm.ingestion.domain.engine import Extraction
from pfm.investments.application import wiring
from pfm.investments.infrastructure.models import (
    Holding,
    InvestmentTransaction,
    LotAllocation,
)
from pfm.ledger.infrastructure.models import JournalEntry
from tests.integration.investments.conftest import *  # noqa: F403

pytestmark = pytest.mark.django_db


def five_folios(make_holding, closing_of_third: str = "10", reader: str = "cas-reader"):
    sections, transactions = [], []
    for n in range(5):
        holding = make_holding(display_name=f"Folio {n}", identifier=f"90000{n}1234")
        ref = holding.account_ref_last4 or str(holding.id)
        sections.append(
            {
                "key": ref,
                "opening": "0",
                "added": "10",
                "removed": "0",
                "closing": closing_of_third if n == 2 else "10",
                "decimals": 3,
                "as_of": "2024-02-01",
            }
        )
        transactions.append(
            {
                "holding_ref": ref,
                "type": "purchase",
                "trade_date": f"2024-01-0{n + 1}",
                "quantity": "10",
                "price": "100",
                "reference": f"r{n}",
            }
        )
    return Extraction(reader, fields={"sections": sections, "transactions": transactions})


def test_a_balanced_five_folio_statement_passes_and_posts_once(make_holding):
    wiring.connect()
    extraction = five_folios(make_holding)
    kind = kinds.get("cas_mf")
    result = kind.gate(extraction)
    assert result.passed
    kind.apply(extraction, uuid.uuid4())
    assert InvestmentTransaction.objects.count() == 5
    kind.apply(extraction, uuid.uuid4())  # the same statement again records nothing new
    assert InvestmentTransaction.objects.count() == 5


def test_a_tampered_statement_is_held_and_nothing_is_created(make_holding):
    wiring.connect()
    extraction = five_folios(make_holding, closing_of_third="11")
    result = kinds.get("cas_mf").gate(extraction)
    assert not result.passed and result.reason
    # the pipeline posts only when the gate passes; nothing exists beyond the holdings made above
    assert InvestmentTransaction.objects.count() == 0
    assert LotAllocation.objects.count() == 0
    assert JournalEntry.objects.count() == 0
    assert Holding.objects.count() == 5


def test_an_ai_read_statement_meets_the_same_gate(make_holding):
    wiring.connect()
    honest = five_folios(make_holding, reader="ai-reader")
    assert kinds.get("cas_mf").gate(honest).passed
    honest.fields["sections"][2]["closing"] = "9.999"
    assert not kinds.get("cas_mf").gate(honest).passed
