"""Load a worked household's seed (T090): sample accounts and postings, never real data."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

from pfm.accounts.application import registration
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext


def read_seed(folder: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((folder / "seed" / "household.json").read_text("utf-8"))
    return data


def load(seed: dict[str, Any], actor: Actor, audit: AuditActor) -> dict[str, uuid.UUID]:
    """Register the accounts and post the transactions. Returns each key's ledger account id."""
    ctx = PostingContext(actor=audit)
    ledger: dict[str, uuid.UUID] = {}
    for item in seed["accounts"]:
        registered = registration.register(
            actor,
            audit,
            registration.Registration(
                type=item["type"],
                nickname=item["nickname"],
                currency="INR",
                open_date=dt.date.fromisoformat(item["open_date"]),
                holders=[(actor.person_id, Decimal(100), None)],
                institution_code=item.get("institution_code"),
                last4=item.get("last4"),
                opening_balance=Money(Decimal(item["opening_balance"]), "INR"),
            ),
            ctx,
        )
        ledger[item["key"]] = registered.account.ledger_account_id
    for txn in seed["transactions"]:
        transactions.record(
            transactions.TransactionRequest(
                kind=txn["kind"],
                date=dt.date.fromisoformat(txn["date"]),
                description=txn["description"],
                amount=Money(Decimal(txn["amount"]), "INR"),
                from_account_id=ledger.get(txn.get("from", "")),
                to_account_id=ledger.get(txn.get("to", "")),
            ),
            actor,
            ctx,
        )
    return ledger
