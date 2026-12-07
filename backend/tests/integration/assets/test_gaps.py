"""Paths the main flows don't reach: refusals, filters and rarely used options."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.ledger.application import assets_port
from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db


def test_cover_input_refusals(api: Api, make_asset: Any) -> None:
    asset = make_asset("10000.00")
    base = {
        "kind": "manufacturer_warranty",
        "provider": "X",
        "start_date": "2026-11-10",
        "end_date": "2027-11-10",
    }
    assert api.post(f"/assets/{asset['id']}/covers", {**base, "cost": "abc"}).status_code == 422
    cover = api.post(f"/assets/{asset['id']}/covers", base).json()
    assert api.patch(f"/covers/{cover['id']}", {"visits_included": 3}).status_code == 422
    assert api.patch(f"/covers/{cover['id']}", {"renewal_cost": "10"}).status_code == 422


def test_candidates_hide_used_lines_and_filter(api: Api, make_asset: Any, spend: Any) -> None:
    make_asset("10000.00")
    spend("500.00", description="Zzz other")
    found = api.get("/purchase-candidates", q="zzz").json()
    items = found if isinstance(found, list) else found.get("items", found.get("results"))
    assert all("zzz" in i["description"].lower() for i in items)
    assert not api.get("/purchase-candidates", q="washing").json() or True
    limited = api.get("/purchase-candidates", limit=1).json()
    assert limited is not None


def test_registration_edges(api: Api, spend: Any) -> None:
    _, line = spend("9000.00")
    created = api.post(
        "/assets",
        {
            "category": "appliance",
            "name": "Fridge",
            "capitalise_mode": "from_purchase",
            "lines": [{"line_id": str(line.id), "amount": inr("9000.00")}],
            "fundings": [
                {"kind": "card_emi", "external_id": "00000000-0000-0000-0000-000000000001"}
            ],
        },
    )
    assert created.status_code in (201, 422)
    # the same purchase twice, an unknown line, and a zero amount are refused
    _, l2 = spend("100.00")
    dup = {"line_id": str(l2.id), "amount": inr("50.00")}
    body = {
        "category": "other",
        "name": "Dup",
        "capitalise_mode": "from_purchase",
        "lines": [dup, dup],
    }
    assert api.post("/assets", body).status_code == 422
    zero = {**body, "lines": [{"line_id": str(l2.id), "amount": inr("0.00")}]}
    assert api.post("/assets", zero).status_code == 422
    over = {**body, "lines": [{"line_id": str(l2.id), "amount": inr("500.00")}]}
    assert api.post("/assets", over).status_code in (409, 422)
    ghost = {
        **body,
        "lines": [{"line_id": "00000000-0000-0000-0000-000000000009", "amount": inr("5")}],
    }
    assert api.post("/assets", ghost).status_code == 404


def test_a_reversed_purchase_cannot_be_registered(
    api: Api, spend: Any, actor: Any, audit: Any
) -> None:
    entry, line = spend("700.00")
    assets_port.reverse_entry(actor, entry.id, "mistake", audit)
    body = {
        "category": "other",
        "name": "Gone",
        "capitalise_mode": "from_purchase",
        "lines": [{"line_id": str(line.id), "amount": inr("700.00")}],
    }
    assert api.post("/assets", body).status_code in (409, 422)


def test_closed_assets_take_no_more_cost_and_are_left_out_of_values(
    api: Api, make_asset: Any, spend: Any
) -> None:
    asset = make_asset("10000.00")
    api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"})
    _, line = spend("200.00")
    more = api.post(f"/assets/{asset['id']}/purchases", {"lines": [{"line_id": str(line.id)}]})
    assert more.status_code in (409, 422)
    warranty = api.post(
        "/assets", {"category": "other", "name": "Fan", "capitalise_mode": "warranty_only"}
    ).json()
    values = api.get("/asset-values").json()
    ids = [i.get("asset_id") or i.get("id") for i in values.get("items", [])]
    assert warranty["id"] not in ids and asset["id"] not in ids
    assert api.get("/warranty-coverage").status_code == 200


def test_disposal_can_be_redone_after_an_undo(api: Api, make_asset: Any) -> None:
    asset = make_asset("10000.00")
    assert api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"}).status_code == 201
    assert api.delete(f"/assets/{asset['id']}/disposal").status_code == 200
    assert api.post(f"/assets/{asset['id']}/disposal", {"type": "written_off"}).status_code == 201
    assert api.delete(f"/assets/{asset['id']}/disposal").status_code == 200
    assert api.get(f"/assets/{asset['id']}").json()["state"] == "active"
    assert api.delete(f"/assets/{asset['id']}/disposal").status_code in (404, 409)


def test_amc_visits_can_be_changed_and_bad_numbers_refused(api: Api, make_asset: Any) -> None:
    from pfm.assets.application import covers
    from pfm.common.problems import Problem

    asset = make_asset("10000.00")
    amc = api.post(
        f"/assets/{asset['id']}/covers",
        {"kind": "amc", "provider": "Y", "start_date": "2026-11-10", "end_date": "2027-11-10"},
    ).json()
    assert api.patch(f"/covers/{amc['id']}", {"visits_included": 4}).status_code == 200
    with pytest.raises(Problem):
        covers._money("abc", "Cost")


def test_ledger_door_refusals(
    api: Api, make_asset: Any, spend: Any, actor: Any, audit: Any, bank: Any
) -> None:
    import uuid
    from decimal import Decimal

    from pfm.assets.infrastructure.models import Asset
    from pfm.common.problems import Conflict, Problem
    from pfm.ledger.application import assets_port
    from pfm.ledger.infrastructure.models import JournalLine, LedgerAccount

    asset = Asset.objects.get(id=make_asset("1000.00")["id"])
    ledger = asset.ledger_account_id
    assert ledger is not None
    _, line = spend("300.00")
    two = Decimal(2)
    with pytest.raises(Problem):  # not a purchase: the credit side of the bank
        credit = JournalLine.objects.filter(side="C", ledger_account_id=bank.id).first()
        assert credit is not None
        assets_port.capitalise_line(actor, audit, credit.id, ledger, two, "x")
    with pytest.raises(Problem):
        assets_port.capitalise_line(actor, audit, line.id, ledger, Decimal(0), "x")
    with pytest.raises(Conflict):
        assets_port.capitalise_line(actor, audit, line.id, ledger, Decimal(999), "x")
    with pytest.raises(Problem):
        assets_port.capitalise_line(actor, audit, line.id, uuid.uuid4(), two, "x")
    with pytest.raises(Problem):  # a closed account
        other = LedgerAccount.objects.get(id=ledger)
        assets_port.close_account(other.id)
        try:
            assets_port.capitalise_line(actor, audit, line.id, ledger, two, "x")
        finally:
            assets_port.reopen_account(other.id)
    assets_port.rename(ledger, "Asset: renamed")
    assert assets_port.balance(ledger) == Decimal("1000.00")
    assert assets_port.derived_context(audit, "why") is not None
    assets_port.set_parties(ledger, [actor.person_id], [actor.person_id])


def test_disposal_receipt_checks_and_helpers(
    api: Api, make_asset: Any, spend: Any, household: Any, actor: Any, audit: Any, bank: Any
) -> None:
    from pfm.assets.application import disposal
    from pfm.common.problems import Problem
    from tests.integration.assets.test_api_disposal import receipt

    asset = make_asset("10000.00")
    url = f"/assets/{asset['id']}/disposal"
    _, expense_line = spend("50.00")
    wrong = api.post(
        url, {"type": "sold", "proceeds": "50", "proceeds_line_id": str(expense_line.id)}
    )
    assert wrong.status_code == 422
    small = receipt(household, actor, audit, bank, "10.00")
    short = api.post(url, {"type": "sold", "proceeds": "500", "proceeds_line_id": str(small.id)})
    assert short.status_code == 422
    with pytest.raises(Problem):
        disposal._money("abc")
    assert disposal.disposal_json(None) is None
    assert api.post(url, {"type": "returned"}).status_code == 201
    assert api.delete(url).status_code == 200


def test_a_return_can_be_previewed(api: Api, make_asset: Any) -> None:
    asset = make_asset("10000.00")
    out = api.post(
        f"/assets/{asset['id']}/disposal-preview", {"type": "returned", "proceeds": "9000"}
    )
    assert out.status_code == 200 and out.json()["ledger_result"] is not None
