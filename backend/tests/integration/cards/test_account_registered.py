"""T007: AccountRegistered creates the profile and the first limit; limit edits keep history."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.cards.infrastructure.models import CardProfile
from tests.integration.cards.conftest import call

pytestmark = pytest.mark.django_db


def test_registering_a_card_creates_profile_and_first_limit(owner_client, folks, card) -> None:
    profile = CardProfile.objects.get(account_id=card["id"])
    [first] = profile.limits.all()
    assert (first.effective_from, first.limit_amount, first.source) == (
        dt.date(2026, 4, 1),
        Decimal("100000.00"),
        "registration",
    )


def test_other_account_types_get_no_profile(owner_client, bank) -> None:
    assert CardProfile.objects.count() == 0


def test_limit_history_and_unknown_limit(owner_client, card) -> None:
    ok = call(
        owner_client,
        "post",
        f"/cards/{card['id']}/limits",
        {"effective_from": "2026-09-01", "limit": {"amount": "150000.00", "currency": "INR"}},
    )
    assert ok.status_code == 201, ok.json()
    unknown = call(
        owner_client,
        "post",
        f"/cards/{card['id']}/limits",
        {"effective_from": "2026-10-01", "limit": None},
    )
    assert unknown.status_code == 201
    listing = call(owner_client, "get", f"/cards/{card['id']}/limits").json()
    assert [row["limit"] and row["limit"]["amount"] for row in listing["results"]] == [
        "100000.00",
        "150000.00",
        None,
    ]
    assert (
        call(
            owner_client,
            "post",
            f"/cards/{card['id']}/limits",
            {"effective_from": "2026-10-01", "limit": None},
        ).status_code
        == 422
    )
    bad = call(
        owner_client,
        "post",
        f"/cards/{card['id']}/limits",
        {"effective_from": "2026-11-01", "limit": {"amount": "-1", "currency": "INR"}},
    )
    assert bad.status_code == 422


def test_editing_the_limit_on_the_account_screen_adds_a_history_row(
    owner_client, card, fixed_clock
) -> None:
    response = owner_client.patch(
        f"/api/v1/financial-accounts/{card['id']}",
        {"credit_limit": {"amount": "120000.00", "currency": "INR"}},
        format="json",
        HTTP_IDEMPOTENCY_KEY="k-edit-limit-0001",
    )
    assert response.status_code == 200, response.json()
    profile = CardProfile.objects.get(account_id=card["id"])
    assert profile.limits.order_by("-effective_from").first().limit_amount == Decimal("120000.00")
