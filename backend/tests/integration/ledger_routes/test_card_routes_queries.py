"""Card routes do not repeat the whole-ledger reads per statement or per bill."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import card_port
from pfm.cards.application import owed
from pfm.cards.infrastructure.models import CardProfile
from tests.integration.cards.conftest import (
    call,
    make_card,
    record,
    spend,
)
from tests.support.volume_transfers import seed_spending

pytestmark = pytest.mark.django_db
STATEMENTS = 12
MAX_TREND_QUERIES = 35  # 12 statements used to cost about 12 x 10 queries


@pytest.fixture
def cards(owner_client: APIClient, folks: dict[str, Any]) -> list[dict[str, Any]]:
    made = [make_card(owner_client, folks, f"Card {n}", f"10{n}0") for n in range(3)]
    for number, card in enumerate(made):
        seed_spending(card["ledger_account_id"], 150, label=f"spend {number}")
        spend(owner_client, card, "2026-10-05", "1200.00")
        for month in range(STATEMENTS):
            day = dt.date(2025, 12, 18) + dt.timedelta(days=30 * month)
            record(
                card,
                f"{number}-{month}",
                statement_date=day,
                due_date=day + dt.timedelta(days=20),
            )
    return made


def test_the_utilisation_trend_costs_a_fixed_number_of_queries(
    owner_client: APIClient, cards: list[dict[str, Any]], django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(MAX_TREND_QUERIES):
        response = call(owner_client, "get", f"/cards/{cards[0]['id']}/utilisation-trend")
    points = response.json()["points"]
    assert response.status_code == 200 and len(points) == STATEMENTS
    assert [p["date"] for p in points] == sorted(p["date"] for p in points)
    assert all(p["state"] in {"within", "over", "unknown"} for p in points)


def test_each_trend_point_equals_the_owed_figure_for_that_day(
    owner_client: APIClient, cards: list[dict[str, Any]], household: Any
) -> None:
    card = card_port.get_card(household_actor(household), cards[0]["id"])
    profile = CardProfile.objects.get(account_id=cards[0]["id"])
    days = [dt.date(2025, 12, 18) + dt.timedelta(days=30 * m) for m in range(STATEMENTS)]
    series = owed.owed_series(profile, card, days)
    for day in days:
        assert series[day] == owed.owed_as_of(profile, card, day)
    points = call(owner_client, "get", f"/cards/{cards[0]['id']}/utilisation-trend").json()[
        "points"
    ]
    assert [p["used"]["amount"] for p in points] == [f"{series[d].total:.2f}" for d in days]


def household_actor(household: Any) -> Any:
    from pfm.identity.application.membership import actor_for

    return actor_for(household["owner"].pk)


def test_card_lists_scale_with_cards_not_statements(
    owner_client: APIClient, cards: list[dict[str, Any]], django_assert_max_num_queries: Any
) -> None:
    # 3 cards with 12 statements each: dues used to cost 91 queries, the card list 93
    for url, most in (("/card-utilisation", 45), ("/card-dues", 40), ("/cards", 82)):
        with django_assert_max_num_queries(most):
            assert call(owner_client, "get", url).status_code == 200


def test_a_plan_that_starts_later_is_left_out_of_earlier_trend_points(
    owner_client: APIClient, cards: list[dict[str, Any]]
) -> None:
    body = {
        "principal": {"amount": "12000.00", "currency": "INR"},
        "start_date": "2026-06-01",
        "annual_rate": "12",
        "tenure_months": 12,
    }
    assert call(owner_client, "post", f"/cards/{cards[0]['id']}/emi-plans", body).status_code == 201
    points = call(owner_client, "get", f"/cards/{cards[0]['id']}/utilisation-trend").json()[
        "points"
    ]
    used = [Decimal(p["used"]["amount"]) for p in points]
    assert used[0] < used[-1]  # statements before the plan start do not carry its principal
