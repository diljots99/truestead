"""T016: the two accounts functions F05 uses (responsibility share, mark a line as a transfer)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.application import holdings, transfers
from pfm.audit.application.services import SYSTEM
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db


def test_responsibility_share_follows_the_holding_versions(
    pair: dict[str, Any], folks: dict[str, Any]
) -> None:
    account = uuid.UUID(pair["hdfc"]["id"])
    start = dt.date(2026, 11, 1)
    assert holdings.responsibility_share(account, folks["owner"], start) == Decimal(1)
    assert holdings.responsibility_share(account, folks["spouse"], start) == Decimal(0)
    assert holdings.responsibility_share(account, folks["owner"], dt.date(2020, 1, 1)) == Decimal(0)


def test_a_categorised_line_can_be_marked_as_a_transfer(
    household: Any, accounts: dict[str, Any]
) -> None:
    owner = actor_for(household["owner"].pk)
    entry = transactions.record(
        transactions.TransactionRequest(
            kind="expense",
            date=dt.date(2026, 11, 3),
            description="Sent to own account",
            amount=Money("500.00"),
            from_account_id=accounts["hdfc"].id,
        ),
        owner,
        PostingContext(actor=SYSTEM),
    )
    line_no = entry.lines.get(ledger_account__type="expense").line_no
    moved = transfers.mark_line_as_transfer(owner, entry.id, line_no)
    new_lines = LedgerAccount.objects.filter(code="SYS-TRANSFER-IN-TRANSIT", lines__entry_id=moved)
    assert new_lines.exists()
