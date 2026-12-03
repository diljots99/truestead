# ruff: noqa: F811
"""The accounts and ledger ports F08 reads through: labels, ledger ids, visibility, reversal."""

from __future__ import annotations

import uuid

import pytest

from pfm.accounts.application import obligation_port as accounts_port
from pfm.identity.application.membership import Actor  # noqa: F401
from pfm.ledger.application import obligation_port as ledger_port
from tests.integration.obligations.conftest import bank, folks, spend  # noqa: F401

pytestmark = pytest.mark.django_db


def test_account_lookups(owner_client, folks, bank) -> None:
    acc = uuid.UUID(bank["id"])
    assert accounts_port.ledger_account_id(acc) == uuid.UUID(bank["ledger_account_id"])
    assert accounts_port.ledger_account_id(uuid.uuid4()) is None
    assert accounts_port.label(acc) == "HDFC Savings"
    assert accounts_port.label(uuid.uuid4()) is None
    assert accounts_port.exists(acc) and not accounts_port.exists(uuid.uuid4())


def test_an_unreversed_entry_is_not_reversed(owner_client, folks, bank) -> None:
    entry = spend(owner_client, bank, "2026-11-30", "10.00")
    assert ledger_port.is_reversed(uuid.UUID(entry["id"])) is False


def test_balance_of_an_unknown_account_is_unknown(owner_client, folks) -> None:
    import datetime as dt

    info = accounts_port.balance_as_of(uuid.uuid4(), dt.date(2026, 12, 1))
    assert info.balance is None and info.as_of is None
