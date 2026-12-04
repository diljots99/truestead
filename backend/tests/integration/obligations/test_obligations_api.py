"""T040, T046: obligations, occurrences, bills, duplicates, skip / waive / restore, end, terms."""

from __future__ import annotations

from typing import Any

import pytest

from tests.integration.obligations.conftest import call, money, new_obligation, terms

pytestmark = pytest.mark.django_db


def occurrences(client: Any, obligation_id: str) -> list[dict[str, Any]]:
    return call(client, "get", f"/obligations/{obligation_id}/occurrences").json()["items"]  # type: ignore[no-any-return]


def test_create_generates_occurrences_and_lists(owner_client, folks) -> None:
    ob = new_obligation(owner_client, folks, property_label="Flat 12")
    assert ob["state"] == "active" and ob["owned_by_other_feature"] is False
    assert len(ob["terms"]) == 1 and ob["terms"][0]["amount"]["amount"] == "1200.00"
    occs = occurrences(owner_client, ob["id"])
    assert occs and occs[0]["due_date"] == "2026-12-05"
    listing = call(owner_client, "get", "/obligations", {"state": "active", "kind": "bill"}).json()
    assert [o["id"] for o in listing["items"]] == [ob["id"]]
    assert call(owner_client, "get", "/obligations", {"state": "ended"}).json()["items"] == []
    got = call(owner_client, "get", f"/obligations/{ob['id']}")
    assert got.status_code == 200 and got.json()["id"] == ob["id"]


def test_validation_errors(owner_client, folks) -> None:
    base = {"kind": "bill", "payee_label": "X", "terms": terms(folks)}
    for body in (
        {**base, "kind": "nope"},
        {**base, "payee_label": "  "},
        {**base, "terms": terms(folks, amount=money("-5"))},
        {**base, "terms": terms(folks, schedule_kind="every_n_months")},
        {**base, "terms": terms(folks, amount={"amount": "abc", "currency": "INR"})},
    ):
        r = call(owner_client, "post", "/obligations", body)
        assert r.status_code in (400, 422), (body, r.json())
    assert (
        call(owner_client, "get", f"/obligations/{'0' * 8}-0000-0000-0000-{'0' * 12}").status_code
        == 404
    )


def test_duplicate_detection_and_confirmation(owner_client, folks) -> None:
    first = new_obligation(owner_client, folks, watched_sender="bills@citypower.example")
    r = call(
        owner_client,
        "post",
        "/obligations",
        {
            "kind": "bill",
            "payee_label": "City Power",
            "watched_sender": "bills@citypower.example",
            "terms": terms(folks),
        },
    )
    assert r.status_code == 409, r.json()
    body = {
        "kind": "bill",
        "payee_label": "City Power",
        "watched_sender": "bills@citypower.example",
        "terms": terms(folks),
        "confirm_duplicate": True,
    }
    second = call(owner_client, "post", "/obligations", body)
    assert second.status_code == 201
    cands = call(owner_client, "get", f"/obligations/{second.json()['id']}/duplicates").json()
    assert cands and "reasons" in cands[0]
    dismissed = call(owner_client, "post", f"/duplicate-candidates/{cands[0]['id']}/dismiss")
    assert dismissed.status_code == 204
    assert call(owner_client, "get", f"/obligations/{second.json()['id']}/duplicates").json() == []
    assert first["id"]


def test_merge_duplicates(owner_client, folks) -> None:
    a = new_obligation(owner_client, folks, watched_sender="x@y.example")
    b = call(
        owner_client,
        "post",
        "/obligations",
        {
            "kind": "bill",
            "payee_label": "City Power",
            "watched_sender": "x@y.example",
            "terms": terms(folks),
            "confirm_duplicate": True,
        },
    ).json()
    cands = call(owner_client, "get", f"/obligations/{b['id']}/duplicates").json()
    merged = call(owner_client, "post", f"/duplicate-candidates/{cands[0]['id']}/merge")
    assert merged.status_code == 200, merged.json()
    states = {
        o["id"]: o["state"] for o in call(owner_client, "get", "/obligations").json()["items"]
    }
    assert "archived" in states.values() or len(states) == 1
    assert a["id"]


def test_change_terms_appends_a_version(owner_client, folks) -> None:
    ob = new_obligation(owner_client, folks)
    r = call(
        owner_client,
        "patch",
        f"/obligations/{ob['id']}",
        {
            "payee_label": "City Power Co",
            "new_terms": terms(folks, amount=money("1500.00"), effective_from="2027-01-01"),
        },
    )
    assert r.status_code == 200, r.json()
    body = r.json()
    assert body["payee_label"] == "City Power Co" and len(body["terms"]) == 2
    assert body["terms"][0]["amount"]["amount"] == "1200.00"  # history untouched
    by_date = {o["due_date"]: o["amount"]["amount"] for o in occurrences(owner_client, ob["id"])}
    assert by_date["2026-12-05"] == "1200.00" and by_date.get("2027-01-05") in ("1500.00", None)


def test_end_series_cancels_future_occurrences(owner_client, folks) -> None:
    ob = new_obligation(owner_client, folks)
    r = call(owner_client, "post", f"/obligations/{ob['id']}/end", {"ended_on": "2026-12-31"})
    assert r.status_code == 200 and r.json()["state"] == "ended"
    left = [o for o in occurrences(owner_client, ob["id"]) if o["due_date"] > "2026-12-31"]
    assert all(o["status"] == "cancelled" for o in left)
    assert (
        call(
            owner_client, "patch", f"/obligations/{ob['id']}", {"new_terms": terms(folks)}
        ).status_code
        == 409
    )


def test_skip_waive_and_restore(owner_client, folks) -> None:
    ob = new_obligation(owner_client, folks)
    occ = occurrences(owner_client, ob["id"])[0]
    skipped = call(owner_client, "post", f"/occurrences/{occ['id']}/skip")
    assert skipped.status_code == 200 and skipped.json()["status"] == "skipped"
    restored = call(owner_client, "post", f"/occurrences/{occ['id']}/restore")
    assert restored.json()["status"] == "expected"
    assert (
        call(
            owner_client,
            "post",
            f"/occurrences/{occ['id']}/waive",
            {"outcome": "waived", "reason": ""},
        ).status_code
        == 400
    )
    waived = call(
        owner_client,
        "post",
        f"/occurrences/{occ['id']}/waive",
        {"outcome": "waived", "reason": "Landlord forgave it"},
    )
    assert waived.json()["status"] == "waived"
    assert (
        call(owner_client, "post", f"/occurrences/{occ['id']}/restore").json()["status"]
        == "expected"
    )


def test_bill_received_sets_amount_and_checks_totals(owner_client, folks) -> None:
    ob = new_obligation(
        owner_client,
        folks,
        terms={"amount": None, "amount_is_fixed": False, "estimate": money("900.00")},
    )
    occ = occurrences(owner_client, ob["id"])[0]
    assert occ["amount_basis"] == "estimated" and occ["amount"]["amount"] == "900.00"
    bad = call(
        owner_client,
        "put",
        f"/occurrences/{occ['id']}/bill",
        {
            "amount_due": money("1000.00"),
            "current_charges": money("900.00"),
            "taxes": money("50.00"),
        },
    )
    assert bad.status_code == 422 and bad.json()["code"] == "bill_total_mismatch"
    good = call(
        owner_client,
        "put",
        f"/occurrences/{occ['id']}/bill",
        {
            "bill_number": "B-77",
            "consumer_number": "123456789012",
            "due_date": "2026-12-09",
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
            "units_used": "230",
            "amount_due": money("1000.00"),
            "current_charges": money("900.00"),
            "taxes": money("100.00"),
            "extras": {"tariff": "domestic"},
            "components": [{"label": "Energy", "amount": money("900.00"), "kind": "charge"}],
        },
    )
    assert good.status_code == 200, good.json()
    d = good.json()
    assert d["status"] == "received" and d["amount"]["amount"] == "1000.00"
    assert d["due_date"] == "2026-12-09"
    assert d["bill"]["consumer_number_masked"].endswith("9012")
    assert "123456789012" not in str(d)
    again = call(
        owner_client, "put", f"/occurrences/{occ['id']}/bill", {"amount_due": money("1010.00")}
    )
    assert again.status_code == 200 and again.json()["amount"]["amount"] == "1010.00"


def test_unknown_occurrence_is_not_found(owner_client) -> None:
    missing = "00000000-0000-4000-8000-000000000000"
    for method, url in (
        ("get", f"/occurrences/{missing}"),
        ("post", f"/occurrences/{missing}/skip"),
        ("get", f"/obligations/{missing}/occurrences"),
        ("delete", f"/matches/{missing}"),
    ):
        assert call(owner_client, method, url).status_code == 404, url


def test_upcoming_filters_totals_and_calendar(owner_client, folks) -> None:
    fixed = new_obligation(owner_client, folks, payee="Gas Co", property_label="Flat 12")
    unknown = new_obligation(
        owner_client,
        folks,
        payee="Water",
        terms={"amount": None, "amount_is_fixed": False, "anchor_date": "2026-12-07"},
    )
    up = call(owner_client, "get", "/upcoming", {"horizon_days": 30}).json()
    assert up["unknown_amount_count"] == 1
    assert up["known_total"]["amount"] == "1200.00"
    assert {i["payee_label"] for i in up["items"]} == {"Gas Co", "Water"}
    only = call(owner_client, "get", "/upcoming", {"property": "Flat 12"}).json()
    assert [i["payee_label"] for i in only["items"]] == ["Gas Co"]
    assert call(owner_client, "get", "/upcoming", {"horizon_days": 0}).status_code == 422
    cal = call(owner_client, "get", "/upcoming/calendar", {"month": "2026-12"})
    assert cal.status_code == 200
    assert call(owner_client, "get", "/upcoming/calendar", {"month": "12-2026"}).status_code == 422
    assert fixed["id"] and unknown["id"]
