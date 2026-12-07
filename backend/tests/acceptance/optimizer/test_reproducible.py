"""T084 (SC-006): the same inputs give byte-identical results, across processes, and a change of
engine version is labelled rather than silently different."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.optimizer.application import analyses
from tests.integration.loans.conftest import actor, audit, bank, folks, make_loan  # noqa: F401

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
SCRIPT = """
import os, json, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import EvaluationRequest, canonical_json
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from decimal import Decimal
from tests.acceptance.optimizer.golden import household
r = engine.evaluate(
    household(), EvaluationRequest(mode="lump_sum", amount=Decimal("200000")), LoanSimulator()
)
print(canonical_json(r))
"""


def digest() -> str:
    out = subprocess.run(  # noqa: S603 (fixed script, this interpreter)
        [sys.executable, "-c", SCRIPT],
        cwd=BACKEND,
        env={
            **os.environ,
            "PYTHONPATH": BACKEND,
            "PYTHONHASHSEED": str(int.from_bytes(os.urandom(2))),
        },
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return hashlib.sha256(out.encode()).hexdigest()


def test_two_processes_agree_byte_for_byte() -> None:
    assert digest() == digest()


@pytest.mark.django_db
def test_an_engine_version_change_is_labelled(
    owner_client: APIClient,
    make_loan: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_loan()
    saved = owner_client.post(
        "/api/v1/optimizer/analyses",
        {"title": "A", "request": {"mode": "lump_sum", "amount": "100000"}},
        format="json",
        HTTP_IDEMPOTENCY_KEY="repro-1",
    ).json()
    again = owner_client.get(f"/api/v1/optimizer/analyses/{saved['id']}/recomputation").json()
    assert again["engine_changed"] is False
    assert again["saved"] == again["current"]
    monkeypatch.setattr(analyses, "ENGINE_VERSION", "9.9.9")
    changed = owner_client.get(f"/api/v1/optimizer/analyses/{saved['id']}/recomputation").json()
    assert changed["engine_changed"] is True
