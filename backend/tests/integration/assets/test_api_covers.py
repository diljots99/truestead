"""US3 and US4 over HTTP: covers, coverage chain, payments, renewals, visits, claims, reminders."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from tests.integration.assets.conftest import Api, inr

pytestmark = pytest.mark.django_db


def add_cover(api: Api, asset: dict[str, Any], **kw: Any) -> dict[str, Any]:
    body = {
        "kind": "manufacturer_warranty",
        "provider": "LG",
        "start_date": "2026-11-10",
        "end_date": "2027-11-09",
    }
    body.update(kw)
    response = api.post(f"/assets/{asset['id']}/covers", body)
    assert response.status_code == 201, response.content
    out: dict[str, Any] = response.json()
    return out


def test_cover_chain_and_status(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    add_cover(api, asset)
    ext = add_cover(
        api,
        asset,
        kind="extended_warranty",
        provider="Bajaj",
        start_date=None,
        end_date="2029-11-09",
        cost=inr("3000.00"),
    )
    assert ext["start_date"] == "2027-11-10"  # starts when the manufacturer's cover ends
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["coverage"]["status"] == "covered" and "then" in detail["coverage"]["text"]
    assert detail["coverage"]["covered_until"] == "2029-11-09"
    assert len(api.get(f"/assets/{asset['id']}/covers").json()["items"]) == 2


def test_unknown_end_is_unknown_not_covered(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    add_cover(api, asset, end_date=None)
    assert api.get(f"/assets/{asset['id']}").json()["coverage"]["status"] == "unknown"


def test_cover_validation(api: Api, make_asset: Any) -> None:
    a = make_asset()
    url = f"/assets/{a['id']}/covers"
    base = {
        "kind": "amc",
        "provider": "Voltas",
        "start_date": "2026-11-10",
        "end_date": "2027-11-09",
    }
    assert api.post(url, {**base, "kind": "magic"}).status_code == 422
    assert api.post(url, {**base, "provider": " "}).status_code == 422
    assert api.post(url, {**base, "end_date": "2026-01-01"}).status_code == 422
    assert (
        api.post(url, {**base, "kind": "manufacturer_warranty", "visits_included": 2}).status_code
        == 422
    )
    assert api.post(url, {**base, "visits_included": -1}).status_code == 422
    assert api.post(url, {**base, "cost": "abc"}).status_code == 422
    assert api.post(url, {**base, "cost": "-1"}).status_code == 422
    assert (
        api.post(url, {"kind": "extended_warranty", "provider": "X"}).status_code == 201
    )  # starts at purchase
    wo = api.post(
        "/assets", {"category": "other", "name": "N", "capitalise_mode": "warranty_only"}
    ).json()["id"]
    bare = api.post(f"/assets/{wo}/covers", {"kind": "amc", "provider": "Y"})
    assert bare.status_code == 422


def test_amc_visits_edit_renew_payment(api: Api, make_asset: Any, spend: Any) -> None:
    asset = make_asset()
    amc = add_cover(
        api, asset, kind="amc", provider="Voltas", visits_included=2, renewal_cost=inr("2500.00")
    )
    assert amc["visits"] == {"included": 2, "used": 0, "remaining": 2, "extra": 0}
    for day in ("2027-01-10", "2027-03-10", "2027-05-10"):
        assert api.post(f"/covers/{amc['id']}/visits", {"visit_date": day}).status_code == 201
    visits = api.get(f"/assets/{asset['id']}/covers").json()["items"][0]["visits"]
    assert visits == {"included": 2, "used": 3, "remaining": 0, "extra": 1}
    assert (
        api.post(
            f"/covers/{amc['id']}/visits", {"visit_date": "2027-06-01", "status": "late"}
        ).status_code
        == 422
    )
    edited = api.patch(
        f"/covers/{amc['id']}",
        {
            "coverage_notes": "Twice a year",
            "reminder_lead_days": 20,
            "cost": "1000",
            "renewal_cost": "2600",
        },
    ).json()
    assert edited["renewal_cost"] == inr("2600.00")
    assert api.patch(f"/covers/{amc['id']}", {"end_date": "2020-01-01"}).status_code == 422
    new = api.post(f"/covers/{amc['id']}/renew", {"end_date": "2028-11-09", "cost": "2600"}).json()
    assert new["start_date"] == "2027-11-10" and new["visits"]["included"] == 2
    assert api.post(f"/covers/{amc['id']}/renew", {"end_date": "2029-11-09"}).status_code == 422
    assert api.post(f"/covers/{new['id']}/renew", {"end_date": "2027-01-01"}).status_code == 422
    entry, line = spend("2600.00", description="AMC renewal")
    paid = api.post(f"/covers/{new['id']}/payments", {"line_id": str(line.id)})
    assert paid.status_code == 201
    api.post(f"/covers/{new['id']}/payments", {"entry_id": str(entry.id)})
    assert len(api.get(f"/assets/{asset['id']}/covers").json()["items"][1]["payments"]) == 1
    assert (
        api.post(f"/covers/{new['id']}/payments", {"entry_id": str(uuid.uuid4())}).status_code
        == 404
    )
    # the payment stays spending: nothing was reclassified by linking it
    from pfm.ledger.infrastructure.models import JournalEntry

    assert (
        JournalEntry.objects.filter(kind="reclassification").count() == 1
    )  # only the registration
    visit_on_warranty = api.post(
        f"/covers/{api.get(f'/assets/{asset["id"]}/covers').json()['items'][0]['id']}/visits",
        {"visit_date": "2027-01-01"},
    )
    assert visit_on_warranty.status_code == 201  # the AMC is the first cover here
    cancelled = api.patch(f"/covers/{new['id']}", {"state": "cancelled"}).json()
    assert cancelled["state"] == "cancelled"
    assert api.patch(f"/covers/{uuid.uuid4()}", {}).status_code == 404


def test_visits_only_on_amc_and_extended_cover_fields(api: Api, make_asset: Any) -> None:
    asset = make_asset()
    warranty = add_cover(api, asset)
    assert (
        api.post(f"/covers/{warranty['id']}/visits", {"visit_date": "2027-01-01"}).status_code
        == 422
    )
    assert api.patch(f"/covers/{warranty['id']}", {"renewal_cost": "5"}).status_code == 422
    assert api.patch(f"/covers/{warranty['id']}", {"visits_included": 2}).status_code == 422


def test_coverage_view_and_reminders(api: Api, make_asset: Any) -> None:
    near = make_asset("60000.00", name="Near")
    add_cover(api, near, start_date="2025-12-20", end_date="2027-01-20")  # today is 2026-11-30
    amc = add_cover(
        api, near, kind="amc", provider="V", start_date="2026-11-01", end_date="2027-01-15"
    )
    far = make_asset("20000.00", name="Far")
    add_cover(api, far, start_date="2026-11-10", end_date="2030-01-01")
    resp = api.get("/warranty-coverage")
    assert resp.status_code == 200, resp.content
    view = resp.json()
    by = {i["name"]: i["status"] for i in view["items"]}
    assert by == {"Near": "expiring", "Far": "covered"}
    assert [i["name"] for i in view["due_soon"]] == ["Near"]
    assert [i["name"] for i in api.get("/warranty-coverage", status="covered").json()["items"]] == [
        "Far"
    ]
    feed = api.get("/asset-reminders", **{"from": "2026-12-01", "to": "2027-01-10"}).json()["items"]
    kinds = {(i["kind"], i["asset_name"]): i for i in feed}
    assert ("warranty_end", "Near") in kinds and kinds[("warranty_end", "Near")][
        "remind_on"
    ] == "2026-12-21"
    assert kinds[("amc_renewal", "Near")]["remind_on"] == "2026-12-31"
    default_feed = api.get("/asset-reminders").json()["items"]
    assert any(i["cover_id"] == amc["id"] for i in default_feed if "cover_id" in i)
    assert not any(
        i["asset_name"] == "Far"
        for i in api.get("/asset-reminders", **{"to": "2027-01-10"}).json()["items"]
    )


def test_claims_lifecycle(api: Api, make_asset: Any, spend: Any) -> None:
    asset = make_asset()
    cover = add_cover(api, asset)
    entry, _ = spend("500.00", description="Visit charge")
    url = f"/assets/{asset['id']}/claims"
    assert api.post(url, {"issue": " "}).status_code == 422
    assert api.post(url, {"issue": "Drum noise", "cover_id": str(uuid.uuid4())}).status_code == 404
    assert (
        api.post(url, {"issue": "Drum noise", "cost_entry_id": str(uuid.uuid4())}).status_code
        == 404
    )
    claim = api.post(
        url,
        {
            "issue": "Drum noise",
            "cover_id": cover["id"],
            "claim_date": "2026-12-01",
            "reference": "CL-1",
            "cost_borne": "500",
            "cost_entry_id": str(entry.id),
        },
    ).json()
    assert claim["status"] == "open" and claim["cost_borne"] == inr("500.00")
    assert any("Invoice" in g for g in claim["documents_needed"]) and any(
        "Warranty card" in g for g in claim["documents_needed"]
    )
    events = f"/claims/{claim['id']}/events"
    assert api.post(events, {"status": "open"}).status_code == 409
    assert (
        api.post(events, {"status": "rejected", "note": "Out of scope"}).json()["status"]
        == "rejected"
    )
    assert api.post(events, {"status": "open", "note": "Appeal"}).json()["status"] == "open"
    done = api.post(events, {"status": "resolved"}).json()
    assert done["status"] == "resolved" and [e["status"] for e in done["events"]] == [
        "open",
        "rejected",
        "open",
        "resolved",
    ]
    assert api.post(events, {"status": "open"}).status_code == 409
    assert api.get(url).json()["items"][0]["id"] == claim["id"]
    assert api.post(f"/claims/{uuid.uuid4()}/events", {"status": "resolved"}).status_code == 404
