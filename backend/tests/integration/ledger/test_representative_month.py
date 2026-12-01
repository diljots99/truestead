"""T103: a representative month (about 300 transactions over 8 accounts): transfers, card bill
payments and loan principal add ₹0.00 to income and expense totals (SC-007)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import opening, queries, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db
FIXTURE = Path(settings.BASE_DIR).parent / "tests" / "fixtures" / "anonymised" / "ledger_month.json"


def d(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def test_transfers_and_card_payments_add_nothing_to_income_or_expense(household: Any) -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(data["accounts"]) == 8 and len(data["transactions"]) >= 300
    owner = actor_for(household["owner"].pk)
    ctx = PostingContext(actor=AuditActor("user", str(household["owner"].pk), "api", ""))
    by_code = {
        a["code"]: LedgerAccount.objects.create(code=a["code"], name=a["name"], type=a["type"])
        for a in data["accounts"]
    }
    expected_income = expected_expense = Decimal(0)
    moved = Decimal(0)
    for t in data["transactions"]:
        kind = t["kind"]
        if kind == "opening":
            opening.set_opening_balance(
                by_code[t["account"]].id, d(t["date"]), Money(t["amount"]), owner, ctx
            )
            continue
        request = transactions.TransactionRequest(
            kind=kind,
            date=d(t["date"]),
            description=kind,
            amount=Money(t["amount"]),
            from_account_id=by_code[t["from"]].id if "from" in t else None,
            to_account_id=by_code[t["to"]].id if "to" in t else None,
            interest_amount=Money(t["interest"]) if "interest" in t else None,
        )
        transactions.record(request, owner, ctx)
        amount = Decimal(t["amount"])
        if kind == "expense":
            expected_expense += amount
        elif kind == "income":
            expected_income += amount
        elif kind == "loan_payment":
            expected_expense += Decimal(t["interest"])  # only the interest is spending
            moved += amount
        else:
            moved += amount
    assert moved > 0 and expected_expense > 0 and expected_income > 0
    totals = queries.category_totals(d("2026-11-01"), d("2026-11-30"))
    income = sum(Decimal(r["total"]["amount"]) for r in totals if r["kind"] == "income")  # type: ignore[index,call-overload]
    expense = sum(Decimal(r["total"]["amount"]) for r in totals if r["kind"] == "expense")  # type: ignore[index,call-overload]
    assert income == expected_income
    assert expense == expected_expense
    report = queries.trial_balance(d("2026-11-30"))
    assert all(t["net"] == "0.00" for t in report["totals_by_currency"])  # type: ignore[attr-defined]
