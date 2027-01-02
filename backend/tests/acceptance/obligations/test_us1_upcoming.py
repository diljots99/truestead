# ruff: noqa: F811
"""T030: US1 AS1-AS3, AS5: one list of what is due, unknown amounts noted, overdue first."""

from __future__ import annotations

import pytest

from tests.integration.obligations.conftest import call, folks, money, new_obligation  # noqa: F401

pytestmark = pytest.mark.django_db


def test_varying_amount_is_listed_without_a_guess_and_the_total_says_so(
    owner_client, folks
) -> None:
    new_obligation(owner_client, folks, payee="Fixed Rent", terms={"anchor_date": "2026-12-08"})
    new_obligation(
        owner_client,
        folks,
        payee="Electricity",
        terms={"amount": None, "amount_is_fixed": False, "anchor_date": "2026-12-09"},
    )
    data = call(owner_client, "get", "/upcoming", {"horizon_days": 30}).json()
    by_payee = {row["payee_label"]: row for row in data["items"]}
    assert by_payee["Electricity"]["amount"] is None
    assert data["unknown_amount_count"] == 1
    assert data["known_total"]["amount"] == "1200.00"


def test_overdue_comes_first_and_says_how_late(owner_client, folks) -> None:
    new_obligation(owner_client, folks, payee="Later", terms={"anchor_date": "2026-12-20"})
    new_obligation(owner_client, folks, payee="Missed", terms={"anchor_date": "2026-11-20"})
    items = call(owner_client, "get", "/upcoming", {"horizon_days": 30}).json()["items"]
    assert items[0]["payee_label"] == "Missed"
    assert items[0]["status"] == "overdue" and items[0]["days_overdue"] > 0


def test_a_property_filter_narrows_the_list(owner_client, folks) -> None:
    new_obligation(owner_client, folks, payee="Flat tax", property_label="Flat 2")
    new_obligation(owner_client, folks, payee="Shop tax", property_label="Shop")
    items = call(owner_client, "get", "/upcoming", {"property": "Flat 2"}).json()["items"]
    assert [row["payee_label"] for row in items] == ["Flat tax"]
