"""Spec 024 R10: a UPI id of an own account strengthens a transfer proposal and hints at outside
transfers. Invented accounts, UPI ids and amounts only."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import transfers, upi_ids
from tests.integration.accounts.conftest import post
from tests.integration.accounts.test_us3_transfers import (
    open_proposals,
    received,
    results,
    sent,
    tx,
)

pytestmark = pytest.mark.django_db


def add_upi(client: APIClient, account: dict[str, Any], value: str) -> None:
    response = post(client, f"/financial-accounts/{account['id']}/upi-ids", {"value": value})
    assert response.status_code == 201, response.json()


def test_a_upi_id_of_the_other_account_is_a_reason_for_the_proposal(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    add_upi(owner_client, pair["sbi"], "Sample.Sbi@Bank")
    add_upi(owner_client, pair["sbi"], "second.sbi@bank")  # many ids on one account
    sent(owner_client, pair, description="UPI/DR/123456789012/Self/BANK/sample.sbi@bank/pay")
    received(owner_client, pair, description="Credit")
    assert transfers.run_matching().proposed == 1
    [proposal] = open_proposals(owner_client)
    assert "own_upi_id" in [r["code"] for r in proposal["reasons"]]


def test_a_upi_id_on_the_receiving_side_counts_too(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    add_upi(owner_client, pair["hdfc"], "sample.hdfc@bank")
    sent(owner_client, pair, description="Transfer")
    received(owner_client, pair, description="UPI/CR/123456789012/Self/BANK/sample.hdfc@bank/x")
    transfers.run_matching()
    [proposal] = open_proposals(owner_client)
    assert "own_upi_id" in [r["code"] for r in proposal["reasons"]]


def test_no_upi_ids_means_no_such_reason(owner_client: APIClient, pair: dict[str, Any]) -> None:
    sent(owner_client, pair, description="UPI/DR/123456789012/Self/BANK/other@bank/pay")
    received(owner_client, pair)
    transfers.run_matching()
    [proposal] = open_proposals(owner_client)
    assert "own_upi_id" not in [r["code"] for r in proposal["reasons"]]
    assert upi_ids.own_upi_accounts("x@bank", {}) == frozenset()


def test_an_outside_transfer_to_an_own_upi_id_names_the_account(
    owner_client: APIClient, pair: dict[str, Any]
) -> None:
    add_upi(owner_client, pair["sbi"], "sample.sbi@bank")
    add_upi(owner_client, pair["hdfc"], "sample.hdfc@bank")
    for day, amount, description in [
        ("2026-11-05", "10000.00", "UPI/DR/123456789012/Self/BANK/sample.sbi@bank/pay"),
        ("2026-11-07", "77.00", "UPI/DR/223456789012/Me/BANK/sample.hdfc@bank/pay"),
        ("2026-11-08", "88.00", "UPI to a shop"),
    ]:
        tx(
            owner_client,
            "transfer",
            day,
            amount,
            from_account_id=pair["out"],
            description=description,
        )
    listed = results(owner_client, "/outside-transfers")
    rows = {r["description"]: r for r in listed}
    to_sbi = rows["UPI/DR/123456789012/Self/BANK/sample.sbi@bank/pay"]
    assert to_sbi["own_upi_account"]["nickname"] == "SBI Savings"
    own_id = rows["UPI/DR/223456789012/Me/BANK/sample.hdfc@bank/pay"]
    assert own_id["own_upi_account"] is None  # its own account's id is not a destination
    assert rows["UPI to a shop"]["own_upi_account"] is None
