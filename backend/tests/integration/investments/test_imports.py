"""Statement kinds: registered with F03, gated, idempotent, and a mismatch opens a difference."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.ingestion.application import kinds
from pfm.ingestion.domain.engine import Extraction
from pfm.investments.application import wiring
from pfm.investments.infrastructure.models import HoldingDiscrepancy, InvestmentTransaction

pytestmark = pytest.mark.django_db


def extraction(holding: Any, closing: str) -> Extraction:
    ref = holding.account_ref_last4 or str(holding.id)
    return Extraction(
        "sample-reader",
        fields={
            "sections": [
                {
                    "key": ref,
                    "opening": "0",
                    "added": "10",
                    "removed": "0",
                    "closing": closing,
                    "decimals": 3,
                    "as_of": "2024-02-01",
                }
            ],
            "transactions": [
                {
                    "holding_ref": ref,
                    "type": "purchase",
                    "trade_date": "2024-01-02",
                    "quantity": "10",
                    "price": "100",
                    "reference": "r1",
                }
            ],
        },
    )


def test_all_kinds_are_registered():
    wiring.connect()
    assert set(kinds.registered()) >= {"cas_mf", "cas_demat", "epf_passbook", "broker_tradebook"}


def test_gate_refuses_a_statement_that_does_not_balance(make_holding):
    wiring.connect()
    kind = kinds.get("cas_mf")
    assert kind.gate(extraction(make_holding(), "10")).passed
    result = kind.gate(extraction(make_holding(), "11"))
    assert not result.passed and result.reason
    assert not kinds.get("cas_mf").gate(Extraction("r")).passed


def test_apply_is_idempotent_and_flags_a_quantity_difference(make_holding):
    wiring.connect()
    holding = make_holding(display_name="Folio A")
    from uuid import uuid4

    ext = extraction(holding, "10")
    kinds.get("cas_mf").apply(ext, uuid4())
    kinds.get("cas_mf").apply(ext, uuid4())
    assert InvestmentTransaction.objects.filter(holding=holding).count() == 1
    assert not HoldingDiscrepancy.objects.exists()
    kinds.get("cas_mf").apply(extraction(holding, "12"), uuid4())
    assert HoldingDiscrepancy.objects.filter(holding=holding, status="open").count() == 1
    assert Decimal("10") == InvestmentTransaction.objects.get(holding=holding).quantity
    assert dt.date(2024, 1, 2) == InvestmentTransaction.objects.get(holding=holding).trade_date
