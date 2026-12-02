"""T075: utilisation with the owed split, an unknown limit, the threshold and the trend."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.cards.application import dto
from tests.integration.cards.conftest import call, make_card, record, spend

pytestmark = pytest.mark.django_db
D = Decimal


def test_scenario_13(owner_client, folks) -> None:
    one = make_card(owner_client, folks, "One", "1111", "100000.00")
    two = make_card(owner_client, folks, "Two", "2222", "200000.00")
    three = make_card(owner_client, folks, "Three", "3333", "50000.00")
    assert (
        call(
            owner_client,
            "post",
            f"/cards/{three['id']}/limits",
            {"effective_from": "2026-11-01", "limit": None},
        ).status_code
        == 201
    )
    spend(owner_client, one, "2026-09-10", "25000.00", "Phone")
    spend(owner_client, one, "2026-10-10", "12000.00")
    record(
        one,
        "a",
        statement_date=dt.date(2026, 10, 18),
        due_date=dt.date(2026, 11, 7),
        opening=D("0"),
        purchases=D("12000.00"),
        payments_credits=D("0"),
        total_due=D("12000.00"),
        emi_conversions=(dto.EmiConversionLine(dto.PlanTerms(D("25000.00"), D("12"), 12), True),),
    )
    spend(owner_client, one, "2026-11-25", "8000.00")
    spend(owner_client, two, "2026-11-20", "15000.00")
    spend(owner_client, three, "2026-11-20", "9000.00")
    data = call(owner_client, "get", "/card-utilisation").json()
    by_name = {c["nickname"]: c for c in data["cards"]}
    first = by_name["One"]
    assert (first["percent"], first["state"]) == ("45.00", "over")
    assert {k: v["amount"] for k, v in first["owed"].items() if isinstance(v, dict)} == {
        "billed": "12000.00",
        "unbilled": "8000.00",
        "emi_unbilled": "25000.00",
        "total": "45000.00",
    }
    assert (by_name["Two"]["percent"], by_name["Two"]["state"]) == ("7.50", "within")
    assert (by_name["Three"]["percent"], by_name["Three"]["state"], by_name["Three"]["limit"]) == (
        None,
        "unknown",
        None,
    )
    assert data["overall"]["percent"] == "20.00"
    assert data["overall"]["excluded"] == ["Three"] and data["overall"]["note"]
    cards = call(owner_client, "get", "/cards").json()["results"]
    assert {c["nickname"]: c["utilisation"]["state"] for c in cards} == {
        "One": "over",
        "Two": "within",
        "Three": "unknown",
    }
    trend = call(owner_client, "get", f"/cards/{one['id']}/utilisation-trend").json()
    assert [p["date"] for p in trend["points"]] == ["2026-10-18"]
    assert call(owner_client, "get", "/cards/" + str(uuid.uuid4())).status_code == 404


def test_threshold_is_a_household_setting(owner_client, folks) -> None:
    one = make_card(owner_client, folks, "One", "1111", "100000.00")
    spend(owner_client, one, "2026-11-20", "20000.00")
    assert call(owner_client, "get", "/card-settings").json() == {
        "utilisation_threshold": "30.00",
        "default_gst_rate": "18.00",
    }
    assert call(owner_client, "get", "/card-utilisation").json()["cards"][0]["state"] == "within"
    done = call(
        owner_client,
        "put",
        "/card-settings",
        {"utilisation_threshold": "10", "default_gst_rate": "18"},
    )
    assert done.status_code == 200 and done.json()["utilisation_threshold"] == "10.00"
    assert call(owner_client, "get", "/card-utilisation").json()["cards"][0]["state"] == "over"
    assert (
        call(
            owner_client,
            "put",
            "/card-settings",
            {"utilisation_threshold": "101", "default_gst_rate": "18"},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "put",
            "/card-settings",
            {"utilisation_threshold": "10", "default_gst_rate": "-1"},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "put",
            "/card-settings",
            {"utilisation_threshold": 10, "default_gst_rate": "18"},
        ).status_code
        == 400
    )
