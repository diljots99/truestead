"""T014: accounts as a net-worth contributor, with shares, freshness and foreign currency."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.application.networth_adapter import AccountsContributor, AccountsShareResolver
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.common.networth_contract import Kind, Side, UnknownReason
from tests.integration.accounts.conftest import inr
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db
D = dt.date
DAY = D(2026, 11, 30)


def split(folks: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"person_id": str(folks["owner"]), "legal_pct": "60", "responsibility_pct": "40"},
        {"person_id": str(folks["spouse"]), "legal_pct": "40", "responsibility_pct": "60"},
    ]


def items_for(day: dt.date = DAY, who: uuid.UUID | None = None) -> dict[str, Any]:
    found = AccountsContributor().positions([day], None, who)[day]
    return {i.label.split(" ····")[0].replace(" (overdrawn)", "").split(" (")[0]: i for i in found}


def test_balances_with_shares_on_both_bases(register: Any, folks: dict[str, Any]) -> None:
    register(nickname="Joint", opening_balance=inr("1000.01"), holders=split(folks))
    item = items_for()["Joint"]
    assert (item.side, item.kind, item.value_inr) == (
        Side.ASSET,
        Kind.BANK_ACCOUNT,
        Decimal("1000.01"),
    )
    assert sum(s.legal_inr for s in item.shares) == item.value_inr
    assert sum(s.responsibility_inr for s in item.shares) == item.value_inr
    assert item.amount_for("legal", folks["owner"]) > item.amount_for(
        "responsibility", folks["owner"]
    )


def test_past_dates_and_account_not_yet_open(register: Any, folks: dict[str, Any]) -> None:
    register(nickname="New", open_date="2026-06-01", opening_balance=inr("10.00"))
    assert "New" not in items_for(D(2026, 5, 31))
    assert items_for(D(2026, 6, 1))["New"].value_inr == Decimal("10.00")


def test_unknown_opening_balance_is_unknown_never_zero(
    register: Any, folks: dict[str, Any]
) -> None:
    body = {"opening_balance": None}
    register(nickname="Mystery", **body)
    item = items_for()["Mystery"]
    assert item.value_inr is None and item.unknown_reason is UnknownReason.UNKNOWN_OPENING_BALANCE


def test_foreign_currency_needs_a_rate(register: Any, accounts: dict[str, Any]) -> None:
    created = register(nickname="USD", currency="USD", opening_balance=None).json()
    account = FinancialAccount.objects.get(id=created["id"])
    FinancialAccount.objects.filter(id=account.id).update(opening_balance_known=True)
    from pfm.ledger.infrastructure.models import LedgerAccount

    post_entry(
        D(2026, 11, 2),
        [
            (LedgerAccount.objects.get(id=account.ledger_account_id), "D", "100"),
            (accounts["equity"], "C", "100"),
        ],
        kind="opening",
    )
    assert items_for()["USD"].unknown_reason is UnknownReason.NO_EXCHANGE_RATE
    rated = AccountsContributor(lambda cur, day: (Decimal("83.5"), D(2026, 11, 29)))
    usd = next(i for i in rated.positions([DAY], None, None)[DAY] if i.label.startswith("USD"))
    assert usd.value_inr == Decimal("8350.00") and usd.native_value == Decimal("100")
    assert usd.fx_rate == Decimal("83.5") and usd.fx_rate_date == D(2026, 11, 29)


def test_overdrawn_account_is_a_liability(register: Any, accounts: dict[str, Any]) -> None:
    created = register(nickname="OD", opening_balance=inr("100.00")).json()
    led = FinancialAccount.objects.get(id=created["id"]).ledger_account_id
    from pfm.ledger.infrastructure.models import LedgerAccount

    post_entry(
        D(2026, 11, 2),
        [(accounts["expenses"], "D", "250"), (LedgerAccount.objects.get(id=led), "C", "250")],
    )
    item = items_for()["OD"]
    assert item.side is Side.LIABILITY and item.value_inr == Decimal("150.00")


def test_freshness_fields_and_missing_months(register: Any, folks: dict[str, Any]) -> None:
    created = register(nickname="Stmt", open_date="2026-08-01").json()
    account = FinancialAccount.objects.get(id=created["id"])
    Statement.objects.create(
        account=account,
        period_start=D(2026, 9, 1),
        period_end=D(2026, 9, 30),
        opening_balance=Decimal(0),
        closing_balance=Decimal(0),
        currency="INR",
        state="reconciled",
        created_by="t",
    )
    item = items_for()["Stmt"]
    assert item.last_reconciled_through == D(2026, 9, 30)
    assert "2026-08" in item.missing_months and "2026-10" in item.missing_months
    assert "2026-09" not in item.missing_months
    assert items_for(D(2026, 9, 30))["Stmt"].fact_status.value == "Verified"
    assert items_for(D(2026, 7, 31)).get("Stmt") is None


def test_wallet_without_statements_has_no_missing_months(register: Any) -> None:
    register(
        nickname="Wallet", type="cash_wallet", institution_code=None, statements_expected=False
    )
    assert items_for()["Wallet"].missing_months == ()


def test_member_sees_only_their_accounts_and_other_name_flag(
    register: Any, folks: dict[str, Any]
) -> None:
    register(nickname="Mine", holders=[{"person_id": str(folks["owner"]), "legal_pct": "100"}])
    register(
        nickname="Hers",
        institution_code="SBI",
        last4="9999",
        holders=[{"person_id": str(folks["spouse"]), "legal_pct": "100"}],
    )
    assert set(items_for(who=folks["spouse"])) == {"Hers"}
    assert set(items_for()) == {"Mine", "Hers"}
    assert items_for()["Hers"].held_in_other_name is False  # no viewer: nothing is "other"
    assert set(items_for(who=folks["owner"])) == {"Mine"}
    assert items_for(who=folks["spouse"])["Hers"].held_in_other_name is False
    assert items_for(who=folks["owner"])["Mine"].held_in_other_name is False


def test_closed_account_is_left_out_and_empty_inputs(register: Any) -> None:
    created = register(nickname="Gone").json()
    FinancialAccount.objects.filter(id=created["id"]).update(close_date=D(2026, 10, 1))
    assert "Gone" not in items_for()
    assert AccountsContributor().positions([], None, None) == {}


def test_changed_since_and_coverage(register: Any) -> None:
    created = register(nickname="Chg").json()
    account = FinancialAccount.objects.get(id=created["id"])
    st = Statement.objects.create(
        account=account,
        period_start=D(2026, 10, 1),
        period_end=D(2026, 10, 31),
        opening_balance=Decimal(0),
        closing_balance=Decimal(0),
        currency="INR",
        created_by="t",
    )
    found = AccountsContributor().changed_since(DAY, dt.datetime(2020, 1, 1, tzinfo=dt.UTC))
    assert [c.id for c in found] == [str(st.id)]
    assert (
        AccountsContributor().changed_since(D(2026, 9, 1), dt.datetime(2020, 1, 1, tzinfo=dt.UTC))
        == []
    )
    assert Kind.FIXED_DEPOSIT in AccountsContributor().coverage().kinds


def test_share_resolver(register: Any, folks: dict[str, Any]) -> None:
    created = register(nickname="Joint", holders=split(folks)).json()
    led = FinancialAccount.objects.get(id=created["id"]).ledger_account_id
    got = AccountsShareResolver().shares([led, uuid.uuid4()], [DAY, D(2000, 1, 1)])
    assert got[(led, DAY)][folks["owner"]].responsibility_pct == Decimal("40")
    assert (led, D(2000, 1, 1)) not in got and len(got) == 1
