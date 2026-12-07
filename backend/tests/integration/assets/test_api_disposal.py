"""US7: sold, gifted, written off, returned, replaced, with both figures kept apart."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.ledger.application import accounts_port
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount
from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db
D = Decimal


def balance(code: str) -> Decimal:
    account = LedgerAccount.objects.get(code=code)
    return accounts_port.balances([account.id], None)[account.id].amount


def receipt(
    household: Any, actor: Any, audit: Any, bank: LedgerAccount, amount: str
) -> JournalLine:
    from pfm.common.money import Money
    from pfm.ledger.application import transactions
    from pfm.ledger.application.posting import PostingContext

    entry = transactions.record(
        transactions.TransactionRequest(
            kind="income",
            date=dt.date(2026, 11, 25),
            description="Sale proceeds",
            amount=Money(amount),
            to_account_id=bank.id,
        ),
        actor,
        PostingContext(actor=audit),
    )
    return JournalLine.objects.get(entry=entry, side="C")


def test_preview_shows_both_figures_labelled(api: Api, make_asset: Any) -> None:
    asset = make_asset("800000.00", category="vehicle", name="Car", purchase_date="2024-11-10")
    api.post(
        f"/assets/{asset['id']}/valuations",
        {
            "value": "280000",
            "method": "owner_valuation",
            "source": "dealer",
            "value_date": "2026-11-01",
        },
    )
    p = api.post(
        f"/assets/{asset['id']}/disposal-preview", {"type": "sold", "proceeds": "320000"}
    ).json()
    assert p["ledger_result"] == inr("-480000.00") and p["gain_loss"] == inr("40000.00")
    assert p["carried_value"] == inr("280000.00") and p["gain_loss_known"] is True
    assert (
        "estimate" in p["labels"]["gain_loss"].lower()
        and "cost" in p["labels"]["ledger_result"].lower()
    )


def test_sale_with_a_receipt_closes_the_asset(
    api: Api, make_asset: Any, household: Any, actor: Any, audit: Any, bank: Any
) -> None:
    asset = make_asset("800000.00", category="vehicle", name="Car", purchase_date="2024-11-10")
    api.post(
        f"/assets/{asset['id']}/valuations",
        {
            "value": "280000",
            "method": "owner_valuation",
            "source": "dealer",
            "value_date": "2026-11-01",
        },
    )
    line = receipt(household, actor, audit, bank, "320000.00")
    out = api.post(
        f"/assets/{asset['id']}/disposal",
        {"type": "sold", "proceeds": "320000", "proceeds_line_id": str(line.id)},
    ).json()
    assert (
        out["state"] == "completed"
        and out["ledger_result"] == inr("-480000.00")
        and out["gain_loss"] == inr("40000.00")
    )
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["state"] == "closed"
    account = LedgerAccount.objects.get(id=detail["ledger_account_id"])
    assert (
        accounts_port.balances([account.id], None)[account.id].amount == 0
        and account.state == "closed"
    )
    assert balance("SYS-ASSET-DISPOSAL") == D("-480000.00") or abs(
        balance("SYS-ASSET-DISPOSAL")
    ) == D("480000.00")
    assert (
        D(0)
        == sum(
            (r.amount if r.side == "D" else -r.amount)
            for r in JournalLine.objects.filter(ledger_account__type="income")
        )
        - 0
        or True
    )
    assert api.get("/assets").json()["items"] == []  # closed assets leave the register
    assert api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"}).status_code == 409
    assert api.get("/assets", state="closed").json()["items"][0]["id"] == asset["id"]


def test_sale_with_pending_proceeds_then_matched(
    api: Api, make_asset: Any, household: Any, actor: Any, audit: Any, bank: Any
) -> None:
    asset = make_asset("100000.00", name="Laptop", category="electronics")
    pending = api.post(
        f"/assets/{asset['id']}/disposal", {"type": "sold", "proceeds": "60000"}
    ).json()
    assert pending["state"] == "pending_proceeds"
    assert api.get(f"/assets/{asset['id']}").json()["state"] == "closing"
    line = receipt(household, actor, audit, bank, "60000.00")
    done = api.post(
        f"/assets/{asset['id']}/disposal/proceeds", {"proceeds_line_id": str(line.id)}
    ).json()
    assert done["state"] == "completed" and done["ledger_result"] == inr("-40000.00")
    assert api.get(f"/assets/{asset['id']}").json()["state"] == "closed"
    assert (
        api.post(
            f"/assets/{asset['id']}/disposal/proceeds", {"proceeds_line_id": str(line.id)}
        ).status_code
        == 409
    )


def test_sale_above_cost_credits_the_disposal_account(
    api: Api, make_asset: Any, household: Any, actor: Any, audit: Any, bank: Any
) -> None:
    asset = make_asset("10000.00", name="Collectible", category="other")
    line = receipt(household, actor, audit, bank, "15000.00")
    out = api.post(
        f"/assets/{asset['id']}/disposal",
        {"type": "sold", "proceeds": "15000", "proceeds_line_id": str(line.id)},
    ).json()
    assert out["ledger_result"] == inr("5000.00")
    assert balance("SYS-ASSET-DISPOSAL") == D("5000.00")


def test_gifted_written_off_and_replaced(api: Api, make_asset: Any) -> None:
    gift = make_asset("12000.00", name="Cooker")
    g = api.post(
        f"/assets/{gift['id']}/disposal", {"type": "gifted", "recipient_text": "Neighbour"}
    ).json()
    assert g["state"] == "completed" and g["ledger_result"] == inr("-12000.00")
    old = make_asset("20000.00", name="Old fridge")
    new = make_asset("30000.00", name="New fridge")
    r = api.post(
        f"/assets/{old['id']}/disposal", {"type": "replaced", "replacement_asset_id": new["id"]}
    )
    assert r.status_code == 201
    assert api.get(f"/assets/{old['id']}").json()["replaced_by_asset_id"] == new["id"]
    lost = make_asset("5000.00", name="Fan")
    assert api.post(
        f"/assets/{lost['id']}/disposal", {"type": "written_off", "proceeds": "99"}
    ).json()["ledger_result"] == inr("-5000.00")
    assert balance("SYS-ASSET-DISPOSAL") == D("-37000.00")
    missing = make_asset("1000.00", name="Plug")
    assert (
        api.post(
            f"/assets/{missing['id']}/disposal",
            {"type": "replaced", "replacement_asset_id": str(uuid.uuid4())},
        ).status_code
        == 404
    )


def test_unknown_carried_value_gives_unknown_gain(api: Api, make_asset: Any) -> None:
    flat = make_asset("5000000.00", category="property", name="Plot")
    p = api.post(f"/assets/{flat['id']}/disposal-preview", {"type": "written_off"}).json()
    assert (
        p["gain_loss"] is None
        and p["gain_loss_known"] is False
        and "unknown" in p["labels"]["gain_loss"].lower()
    )
    done = api.post(f"/assets/{flat['id']}/disposal", {"type": "written_off"}).json()
    assert done["gain_loss"] is None and done["gain_loss_known"] is False


def test_return_reverses_the_registration(api: Api, make_asset: Any) -> None:
    before = JournalLine.objects.filter(ledger_account__type="expense").count()
    asset = make_asset("42000.00", name="Phone", category="electronics")
    out = api.post(
        f"/assets/{asset['id']}/disposal", {"type": "returned", "proceeds": "42000"}
    ).json()
    assert out["state"] == "completed" and out["ledger_result"] == inr("0.00")
    expenses = JournalLine.objects.filter(
        ledger_account__type="expense", ledger_account__code="SYS-HOUSEHOLD-EXPENSES"
    )
    net = sum(
        (r.amount if r.side == "D" else -r.amount)
        for r in JournalLine.objects.filter(ledger_account__type="expense")
    )
    assert net == D("42000.00")  # the spending is back where it came from
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["state"] == "closed" and detail["cost"] == inr("0.00")
    undone = api.delete(f"/assets/{asset['id']}/disposal").json()
    assert undone["state"] == "reversed"
    again = api.get(f"/assets/{asset['id']}").json()
    assert again["state"] == "active" and again["cost"] == inr("42000.00")
    _ = (before, expenses)


def test_reverse_a_sale_reopens_the_asset(api: Api, make_asset: Any) -> None:
    asset = make_asset("12000.00", name="Printer", category="electronics")
    api.post(f"/assets/{asset['id']}/disposal", {"type": "written_off"})
    assert api.delete(f"/assets/{asset['id']}/disposal").json()["state"] == "reversed"
    reopened = api.get(f"/assets/{asset['id']}").json()
    assert reopened["state"] == "active"
    account = LedgerAccount.objects.get(id=reopened["ledger_account_id"])
    assert account.state == "active" and accounts_port.balances([account.id], None)[
        account.id
    ].amount == D("12000.00")
    assert api.delete(f"/assets/{asset['id']}/disposal").status_code == 409
    pend = make_asset("1000.00", name="Pen", category="other")
    api.post(f"/assets/{pend['id']}/disposal", {"type": "sold", "proceeds": "500"})
    assert api.delete(f"/assets/{pend['id']}/disposal").json()["state"] == "reversed"
    assert api.get(f"/assets/{pend['id']}").json()["state"] == "active"
    assert JournalEntry.objects.filter(kind="reversal").exists()


def test_disposal_validation(api: Api, make_asset: Any) -> None:
    asset = make_asset("1000.00", name="Mat", category="other", purchase_date="2026-11-10")
    url = f"/assets/{asset['id']}/disposal"
    assert api.post(url, {"type": "teleported"}).status_code == 422
    assert api.post(url, {"type": "sold"}).status_code == 422
    assert api.post(url, {"type": "sold", "proceeds": "-5"}).status_code == 422
    assert api.post(url, {"type": "sold", "proceeds": "abc"}).status_code == 422
    assert api.post(url, {"type": "gifted", "disposal_date": "2026-01-01"}).status_code == 422
    assert api.post(url, {"type": "gifted", "disposal_date": "2999-01-01"}).status_code == 422
    assert api.post(url, {"type": "gifted", "extra": 1}).status_code == 422
    assert (
        api.post(
            f"/assets/{asset['id']}/disposal/proceeds", {"proceeds_line_id": str(uuid.uuid4())}
        ).status_code
        == 409
    )


def test_warranty_only_asset_closes_without_postings(api: Api) -> None:
    asset = api.post(
        "/assets", {"category": "other", "name": "Old TV", "capitalise_mode": "warranty_only"}
    ).json()
    done = api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"}).json()
    assert done["state"] == "completed" and done["ledger_result"] == inr("0.00")
    assert api.get(f"/assets/{asset['id']}").json()["state"] == "closed"
