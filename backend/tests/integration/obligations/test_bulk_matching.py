"""A bulk posting hands its entries to obligation matching together: same result as one by one."""

from __future__ import annotations

import pytest

from pfm.common import events
from pfm.ledger.application.events import EntriesPosted
from tests.integration.obligations.conftest import new_obligation, spend
from tests.integration.obligations.test_matching import detail, first_occurrence

pytestmark = pytest.mark.django_db


def test_a_collected_payment_is_matched_when_an_occurrence_is_open(
    owner_client, folks, bank
) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    with events.collect(EntriesPosted):
        spend(owner_client, bank, "2026-11-30", "1200.00")
        assert detail(owner_client, occ["id"])["status"] == "expected"  # held back until the end
    assert detail(owner_client, occ["id"])["status"] == "paid"


def test_a_collected_payment_far_from_any_occurrence_is_skipped(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    with events.collect(EntriesPosted):
        spend(owner_client, bank, "2026-09-01", "1200.00")
    assert detail(owner_client, occ["id"])["status"] == "expected"
