# ruff: noqa: F811
"""specs/026: one payment for one or more bills is a posted line plus its matches."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.obligations.conftest import (  # noqa: F401
    bank,
    call,
    folks,
    money,
    new_obligation,
    spend,
)
from tests.integration.obligations.test_features_api import occs

pytestmark = pytest.mark.django_db


def bill(client: APIClient, folks: dict[str, Any], payee: str, amount: str = "1200.00", **kw: Any):
    ob = new_obligation(client, folks, payee=payee, terms={"amount": money(amount), **kw})
    return ob, occs(client, ob["id"])[0]


def body(bank: dict[str, Any], *lines: tuple[str, str], **over: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "from_account_id": bank["ledger_account_id"],
        "date": "2026-11-30",
        "method": "UPI",
        "bills": [{"occurrence_id": o, "amount": money(a)} for o, a in lines],
    }
    out.update(over)
    return out


def pay(client: APIClient, payload: dict[str, Any]) -> Any:
    return call(client, "post", "/bill-payments", payload)


def test_one_payment_settles_two_bills_and_keeps_the_rest_unapplied(
    owner_client, folks, bank
) -> None:
    _, power = bill(owner_client, folks, "City Power")
    _, water = bill(owner_client, folks, "Water Board", "300.00")
    made = pay(
        owner_client,
        body(
            bank,
            (power["id"], "1200.00"),
            (water["id"], "100.00"),
            total=money("1500.00"),
            reference="UTR1",
        ),
    )
    assert made.status_code == 201, made.json()
    p = made.json()
    assert (p["total"]["amount"], p["applied"]["amount"], p["not_applied"]["amount"]) == (
        "1500.00",
        "1300.00",
        "200.00",
    )
    assert (p["method"], p["reference"], p["state"], p["recorded_here"]) == (
        "UPI",
        "UTR1",
        "active",
        True,
    )
    assert p["account_label"] and p["description"] == "Payment for 2 bills"
    assert {(b["payee_label"], b["status"]) for b in p["bills"]} == {
        ("City Power", "paid"),
        ("Water Board", "partly_paid"),
    }
    listed = call(owner_client, "get", "/bill-payments").json()
    assert [x["id"] for x in listed["items"]] == [p["id"]]
    assert call(owner_client, "get", f"/bill-payments/{p['id']}").json() == p


def test_one_bill_paid_in_full_and_reversed(owner_client, folks, bank) -> None:
    _, power = bill(owner_client, folks, "City Power")
    p = pay(owner_client, body(bank, (power["id"], "1200.00"))).json()
    assert p["description"] == "City Power" and p["not_applied"]["amount"] == "0.00"
    undone = call(owner_client, "post", f"/bill-payments/{p['id']}/reverse")
    assert undone.status_code == 200, undone.json()
    assert undone.json()["state"] == "reversed"
    assert undone.json()["applied"]["amount"] == "0.00"
    assert undone.json()["bills"][0]["status"] != "paid"
    again = call(owner_client, "post", f"/bill-payments/{p['id']}/reverse")
    assert again.status_code == 409


def test_a_bank_line_matched_elsewhere_is_a_payment_and_reversing_only_unlinks(
    owner_client, folks, bank
) -> None:
    ob, _ = bill(owner_client, folks, "City Power", anchor_date="2026-12-05")
    spend(owner_client, bank, "2026-11-30", "1200.00")
    [p] = call(owner_client, "get", "/bill-payments").json()["items"]
    assert p["recorded_here"] is False and p["method"] is None and p["reference"] == ""
    undone = call(owner_client, "post", f"/bill-payments/{p['id']}/reverse").json()
    assert undone["state"] == "reversed"
    assert occs(owner_client, ob["id"])[0]["status"] != "paid"


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"total": money("10.00")}, 422),
        ({"total": money("1200.005")}, 422),
        ({"method": "Barter"}, 400),
        ({"bills": []}, 400),
    ],
)
def test_bad_payments_post_nothing(owner_client, folks, bank, change, status) -> None:
    _, power = bill(owner_client, folks, "City Power")
    payload = body(bank, (power["id"], "1200.00"))
    payload.update(change)
    assert pay(owner_client, payload).status_code == status
    assert call(owner_client, "get", "/bill-payments").json()["items"] == []


def test_bills_that_cannot_be_paid_are_refused(owner_client, folks, bank) -> None:
    _, power = bill(owner_client, folks, "City Power")
    unknown = occs(
        owner_client,
        new_obligation(
            owner_client,
            folks,
            payee="Phone",
            terms={"amount": None, "amount_is_fixed": False},
        )["id"],
    )[0]
    x = power["id"]
    for lines in (
        [(x, "1200.01")],
        [(x, "0")],
        [(x, "1.001")],
        [(x, "1.00"), (x, "1.00")],
        [(unknown["id"], "5.00")],
    ):
        assert pay(owner_client, body(bank, *lines)).status_code == 422, lines
    assert pay(owner_client, body(bank, (str(uuid.uuid4()), "5.00"))).status_code == 404
    call(owner_client, "post", f"/occurrences/{x}/skip")
    assert pay(owner_client, body(bank, (x, "5.00"))).status_code == 409


def test_a_bill_paid_in_advance_is_refused(owner_client, folks, bank) -> None:
    ob, first = bill(owner_client, folks, "City Power")
    p = pay(owner_client, body(bank, (first["id"], "1200.00"))).json()
    covered = call(
        owner_client,
        "post",
        f"/obligations/{ob['id']}/advance-coverage",
        {
            "match_id": p["bills"][0]["match_id"],
            "first_occurrence_id": first["id"],
            "periods_covered": 2,
        },
    )
    assert covered.status_code == 201, covered.json()
    second = occs(owner_client, ob["id"])[1]
    assert pay(owner_client, body(bank, (second["id"], "5.00"))).status_code == 409


def test_another_household_and_a_member_see_only_their_own(
    owner_client, folks, bank, member, other_household
) -> None:
    client, _ = member
    _, power = bill(owner_client, folks, "City Power")
    p = pay(owner_client, body(bank, (power["id"], "1200.00"))).json()
    assert call(client, "get", "/bill-payments").json()["items"] == []
    assert call(client, "get", f"/bill-payments/{p['id']}").status_code == 404
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    with tenancy.tenant_context(other_household["tenant"].id):
        assert call(stranger, "get", "/bill-payments").json()["items"] == []
        assert call(stranger, "get", f"/bill-payments/{p['id']}").status_code == 404
        assert call(stranger, "post", f"/bill-payments/{p['id']}/reverse").status_code == 404


def test_unmatching_a_recorded_payment_leaves_it_reversible(owner_client, folks, bank) -> None:
    _, power = bill(owner_client, folks, "City Power")
    p = pay(owner_client, body(bank, (power["id"], "1200.00"))).json()
    match_id = p["bills"][0]["match_id"]
    assert call(owner_client, "delete", f"/matches/{match_id}").status_code in (200, 204)
    now = call(owner_client, "get", f"/bill-payments/{p['id']}").json()
    assert (now["state"], now["bills"], now["not_applied"]["amount"]) == ("active", [], "1200.00")
    undone = call(owner_client, "post", f"/bill-payments/{p['id']}/reverse")
    assert undone.status_code == 200, undone.json()
    assert undone.json()["state"] == "reversed"
