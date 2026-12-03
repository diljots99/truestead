# ruff: noqa: F811
"""T150 (SC-002): 95% of fixed-amount payments are matched or proposed, none wrongly paid."""

from __future__ import annotations

import pytest

from tests.integration.obligations.conftest import bank, call, folks, money, new_obligation, spend  # noqa: F401
from tests.integration.obligations.test_features_api import occs

pytestmark = pytest.mark.django_db


def test_nearly_every_fixed_payment_is_matched_or_proposed(owner_client, folks, bank) -> None:
    payees = [f"Biller {n}" for n in range(1, 13)]
    for n, payee in enumerate(payees):
        amount = f"{1000 + n * 137}.00"
        new_obligation(
            owner_client,
            folks,
            payee=payee,
            terms={"amount": money(amount), "anchor_date": f"2026-12-{(n % 20) + 3:02d}"},
        )
        spend(owner_client, bank, "2026-11-30", amount, payee)
    handled = wrong = 0
    for item in call(owner_client, "get", "/obligations").json()["items"]:
        first = occs(owner_client, item["id"])[0]
        d = call(owner_client, "get", f"/occurrences/{first['id']}").json()
        if d["matches"] or d["proposals"]:
            handled += 1
        paid_amount = d["amount"]["amount"] if d["amount"] else None
        if d["matches"] and sum(float(m["amount"]["amount"]) for m in d["matches"]) != float(
            paid_amount
        ):
            wrong += 1
    assert handled / len(payees) >= 0.95
    assert wrong == 0
