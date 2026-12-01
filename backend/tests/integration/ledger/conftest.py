"""Ledger test fixtures shared across user stories."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.models import LedgerAccountParty


@pytest.fixture
def member(household: Any, accounts: dict[str, Any]) -> tuple[APIClient, Any]:
    """A member who holds ICICI Card only."""
    from pfm.identity.application.membership import add_member
    from tests.conftest import make_user

    user = make_user("member@example.test")
    membership = add_member(user, "Member")
    LedgerAccountParty.objects.create(
        ledger_account=accounts["icici"], person_id=membership.person_id, relation="holder"
    )
    client = APIClient()
    client.force_authenticate(user)
    return client, membership
