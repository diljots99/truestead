"""The remaining API endpoints: shares, stated values, reveal, corporate actions, reallocations,
metal items, SIPs, discrepancies, cash legs, reports, and the refusals each one makes."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.investments.application import discrepancies
from tests.integration.investments.test_api import call

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


@pytest.fixture
def reauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "pfm.identity.application.auth.recently_authenticated", lambda request: True
    )


@pytest.fixture
def held(make_holding: Any) -> Any:
    return make_holding(identifier="12345678/90", identifier_kind="folio")


def test_holding_reads_lots_valuation_and_shares(owner_client, held, buy, people):
    buy(held, D(2024, 1, 2), "10", "100")
    base = f"/investments/holdings/{held.id}"
    assert call(owner_client, "get", base).status_code == 200
    assert call(owner_client, "get", f"{base}/lots").json()["results"]
    assert call(owner_client, "get", f"{base}/valuation").status_code == 200
    shares = call(owner_client, "get", f"{base}/shares").json()["results"]
    assert shares[0]["legal_pct"].startswith("100")
    assert call(owner_client, "get", base, {"as_of": "nonsense"}).status_code == 422
    new = call(
        owner_client,
        "post",
        f"{base}/shares",
        {
            "effective_from": "2024-06-01",
            "shares": [
                {"person_id": str(people["owner"]), "legal_pct": "60"},
                {"person_id": str(people["spouse"]), "legal_pct": "40"},
            ],
            "reason": "gift",
        },
    )
    assert new.status_code == 201, new.content
    bad = call(
        owner_client,
        "post",
        f"{base}/shares",
        {
            "effective_from": "2024-07-01",
            "shares": [{"person_id": str(people["owner"]), "legal_pct": "60"}],
        },
    )
    assert bad.status_code == 422


def test_reveal_needs_a_recent_login_and_never_caches(owner_client, held, reauthenticated):
    response = call(owner_client, "post", f"/investments/holdings/{held.id}/reveal-identifier")
    assert response.status_code == 200, response.content
    assert response.json()["identifier"] == "12345678/90"
    assert response["Cache-Control"] == "no-store"


def test_stated_values_are_recorded(owner_client, held):
    response = call(
        owner_client,
        "post",
        f"/investments/holdings/{held.id}/stated-values",
        {
            "as_of": "2024-06-01",
            "amount": "5000",
            "source_kind": "owner_estimate",
            "basis_note": "last round",
        },
    )
    assert response.status_code == 201, response.content
    assert response.json()["amount"].startswith("5000")


def test_corporate_actions_and_reallocation_endpoints(owner_client, held, buy, fund):
    buy(held, D(2024, 1, 2), "10", "100")
    action = call(
        owner_client,
        "post",
        "/investments/corporate-actions",
        {
            "instrument_id": str(fund.id),
            "kind": "split",
            "effective_date": "2024-03-01",
            "ratio_num": 2,
            "ratio_den": 1,
        },
    )
    assert action.status_code == 201, action.content
    assert call(owner_client, "get", "/investments/reallocations").status_code == 422
    plan = call(owner_client, "get", "/investments/reallocations", {"holding_id": str(held.id)})
    assert plan.status_code == 200
    applied = call(owner_client, "post", f"/investments/reallocations/{held.id}/apply")
    assert applied.status_code == 200


def test_returns_allocation_target_and_retirement(owner_client, held, buy):
    buy(held, D(2024, 1, 2), "10", "100")
    ok = call(
        owner_client,
        "get",
        "/investments/returns",
        {"scope": "portfolio", "period": "custom", "start": "2024-01-01", "end": "2024-06-01"},
    )
    assert ok.status_code == 200, ok.content
    assert call(owner_client, "get", "/investments/returns", {"period": "7y"}).status_code == 422
    target = call(
        owner_client,
        "put",
        "/investments/allocation/target",
        {"effective_from": "2024-01-01", "parts": {"equity": "60", "debt": "40"}},
    )
    assert target.status_code == 200, target.content
    assert (
        call(owner_client, "get", "/investments/allocation", {"view": "legal"}).status_code == 200
    )
    assert call(owner_client, "get", "/investments/retirement").status_code == 200


def test_metal_items_pledge_and_release(owner_client, people):
    item = call(
        owner_client,
        "post",
        "/investments/metal-items",
        {
            "metal": "gold",
            "description": "Coin",
            "weight_grams": "10",
            "purity": "24K",
            "effective_from": "2024-01-01",
            "shares": [{"person_id": str(people["owner"]), "legal_pct": "100"}],
        },
    )
    assert item.status_code == 201, item.content
    item_id = item.json()["id"]
    loan = str(uuid.uuid4())
    pledged = call(
        owner_client,
        "post",
        f"/investments/metal-items/{item_id}/pledge",
        {"loan_id": loan, "from_date": "2024-02-01"},
    )
    assert pledged.status_code == 201, pledged.content
    released = call(
        owner_client,
        "post",
        f"/investments/metal-items/{item_id}/release",
        {"on": "2024-03-01"},
    )
    assert released.status_code == 201, released.content
    missing = call(
        owner_client,
        "post",
        f"/investments/metal-items/{uuid.uuid4()}/release",
        {"on": "2024-03-01"},
    )
    assert missing.status_code == 404


def test_sip_lifecycle(owner_client, held):
    made = call(
        owner_client,
        "post",
        "/investments/sips",
        {
            "holding_id": str(held.id),
            "amount": "1000",
            "day_of_month": 5,
            "start_date": "2024-01-05",
        },
    )
    assert made.status_code == 201, made.content
    assert call(owner_client, "get", "/investments/sips").status_code == 200
    changed = call(
        owner_client, "patch", f"/investments/sips/{made.json()['id']}", {"status": "paused"}
    )
    assert changed.status_code == 200, changed.content


def test_discrepancies_and_their_resolution(owner_client, held, buy, audit):
    buy(held, D(2024, 1, 2), "10", "100")
    row = discrepancies.open_if_different(audit, held, D(2024, 2, 1), dec("12"), 3)
    assert row is not None
    listed = call(owner_client, "get", "/investments/discrepancies").json()["results"]
    assert listed[0]["statement_quantity"].startswith("12")
    resolved = call(
        owner_client,
        "post",
        f"/investments/discrepancies/{row.id}/resolve",
        {"status": "statement_wrong", "note": "registrar typo"},
    )
    assert resolved.status_code == 200, resolved.content
    assert call(owner_client, "get", "/investments/discrepancies").json()["results"] == []


def test_cash_leg_listing_match_and_unmatch(owner_client, held, buy):
    row = buy(held, D(2024, 1, 2), "10", "100")
    legs = call(owner_client, "get", "/investments/cash-legs").json()["results"]
    assert legs[0]["transaction"]["id"] == str(row.id)
    refused = call(
        owner_client,
        "post",
        f"/investments/cash-legs/{row.id}/match",
        {"entry_id": str(uuid.uuid4()), "line_no": 1},
    )
    assert refused.status_code >= 400
    unmatched = call(owner_client, "post", f"/investments/cash-legs/{row.id}/unmatch")
    assert unmatched.status_code >= 400
    assert (
        call(owner_client, "post", f"/investments/cash-legs/{uuid.uuid4()}/unmatch").status_code
        == 404
    )


def test_reports_take_a_year(owner_client):
    assert (
        call(owner_client, "get", "/investments/reports/realised-gains", {"fy": 2024}).status_code
        == 200
    )
    assert (
        call(owner_client, "get", "/investments/reports/foreign-assets", {"year": 2024}).status_code
        == 200
    )


def test_unknown_transaction_and_holding_are_404(owner_client):
    bogus = uuid.uuid4()
    assert (
        call(
            owner_client, "post", f"/investments/transactions/{bogus}/reverse", {"reason": "x"}
        ).status_code
        == 404
    )
    assert call(owner_client, "get", f"/investments/holdings/{bogus}").status_code == 404
    assert isinstance(owner_client, APIClient)


def test_transactions_filter_by_holding(owner_client, held, buy):
    buy(held, D(2024, 1, 2), "10", "100")
    listed = call(owner_client, "get", "/investments/transactions", {"holding_id": str(held.id)})
    assert len(listed.json()["results"]) == 1


def test_a_non_owner_legal_holder_can_reveal(audit, make_holding, people):
    from types import SimpleNamespace

    from pfm.investments.application import identifiers

    holding = make_holding(
        shares=[(people["spouse"], dec(100), dec(100))],
        identifier="12345678/90",
        identifier_kind="folio",
    )
    spouse = SimpleNamespace(is_owner=False, person_id=people["spouse"])
    value, _ = identifiers.reveal(spouse, audit, holding)  # type: ignore[arg-type]
    assert value == "12345678/90"


def test_instrument_search(owner_client, fund):
    found = call(owner_client, "get", "/investments/instruments", {"q": "Sample Fund"})
    assert found.status_code == 200
    assert fund.identifier in [r["identifier"] for r in found.json()["results"]]
    assert call(owner_client, "get", "/investments/instruments", {"q": "x"}).status_code == 422
    assert call(owner_client, "get", "/investments/instruments", {"q": fund.identifier}).json()[
        "results"
    ]


def test_a_metal_holding_shows_its_item_and_pledge(owner_client, people):
    made = call(
        owner_client,
        "post",
        "/investments/metal-items",
        {
            "metal": "gold",
            "description": "Bangle",
            "weight_grams": "20",
            "purity": "22K",
            "effective_from": "2024-01-01",
            "shares": [{"person_id": str(people["owner"]), "legal_pct": "100"}],
        },
    ).json()
    view = call(owner_client, "get", f"/investments/holdings/{made['holding_id']}").json()
    assert view["metal_item_id"] == made["id"] and view["pledged"] is False
    assert view["cost"] is None and view["gain"] is None  # inherited: cost and gain unknown
    call(
        owner_client,
        "post",
        f"/investments/metal-items/{made['id']}/pledge",
        {"loan_id": str(uuid.uuid4()), "from_date": "2024-02-01"},
    )
    again = call(owner_client, "get", f"/investments/holdings/{made['holding_id']}").json()
    assert again["pledged"] is True


def test_a_metal_holding_with_no_item_shows_no_pledge(owner_client, make_holding):
    holding = make_holding(kind="physical_metal", display_name="Loose gold", instrument_id=None)
    view = call(owner_client, "get", f"/investments/holdings/{holding.id}").json()
    assert view["metal_item_id"] is None and view["pledged"] is False
