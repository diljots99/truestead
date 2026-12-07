"""Helpers for the insurance integration tests."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from pfm.insurance.infrastructure.models import Policy


@pytest.fixture
def owner_person(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person


def new_policy(proposer: Any, **overrides: Any) -> Policy:
    fields: dict[str, Any] = dict(
        policy_type="term_life",
        treatment="protection",
        provider_kind="self_paid",
        insurer_name="Sample Life Insurer",
        proposer_person_id=getattr(proposer, "id", proposer),
        original_start_date=dt.date(2025, 1, 1),
        term_start_date=dt.date(2026, 1, 1),
        term_end_date=dt.date(2026, 12, 31),
        sum_assured=Decimal("10000000"),
    )
    fields.update(overrides)
    return Policy.objects.create(**fields)


@pytest.fixture
def make_policy(owner_person: Any) -> Any:
    def make(**overrides: Any) -> Policy:
        return new_policy(owner_person, **overrides)

    return make
