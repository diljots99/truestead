"""F02 ledger additions: linking any two entries, unlinking, and moving between system accounts."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import links
from pfm.ledger.infrastructure.models import EntryLink, JournalEntry, LedgerAccount

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "tester", "api", "")


def spend(client: APIClient, account: Any, amount: str = "100.00") -> JournalEntry:
    response = client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-05",
            "description": "x",
            "amount": {"amount": amount, "currency": "INR"},
            "from_account_id": str(account.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"k-{amount}-{account.code}-0000001",
    )
    assert response.status_code == 201, response.json()
    return JournalEntry.objects.get(id=response.json()["id"])


def test_two_entries_are_linked_once_and_unlinked_with_a_reason(
    owner_client: APIClient, accounts: dict[str, Any], household: Any, member: tuple[APIClient, Any]
) -> None:
    owner = actor_for(household["owner"].pk)
    other = actor_for(member[1].user_id)
    first, second, third = (
        spend(owner_client, accounts["hdfc"]),
        spend(owner_client, accounts["icici"]),
        spend(owner_client, accounts["hdfc"], "5.00"),
    )
    with pytest.raises(NotVisible):
        links.link_entries(first, second, other, AUDIT)
    with pytest.raises(links.NotACounterpart):
        links.link_entries(first, first, owner, AUDIT)
    link = links.link_entries(first, second, owner, AUDIT)
    with pytest.raises(Conflict):
        links.link_entries(first, third, owner, AUDIT)
    with pytest.raises(NotVisible):
        links.unlink(link, "because", other, AUDIT)
    with pytest.raises(Problem):
        links.unlink(link, " ", owner, AUDIT)
    row = links.unlink(link, "wrong pair", owner, AUDIT)
    assert row.unlinks_link_id == link.id and not links.is_linked(first.id)
    with pytest.raises(Conflict):
        links.unlink(link, "again", owner, AUDIT)
    again = links.link_entries(first, second, owner, AUDIT)  # a pair can be linked again
    assert again.id != link.id and EntryLink.objects.filter(unlinks_link=link).count() == 1


def test_a_reclassification_between_system_accounts_of_one_type_is_allowed_between_others_not(
    owner_client: APIClient, accounts: dict[str, Any], household: Any
) -> None:
    from pfm.ledger.application import reclassification
    from pfm.ledger.application.posting import PostingContext

    owner = actor_for(household["owner"].pk)
    entry = spend(owner_client, accounts["hdfc"])
    ctx = PostingContext(actor=AUDIT)
    # Household expenses (system) to Uncategorised expense (system): both expense accounts
    uncategorised = LedgerAccount.objects.get(code="SYS-UNCAT-EXPENSE")
    moved = reclassification.reclassify(entry, 1, uncategorised.id, "test", owner, ctx)
    assert moved.kind == "reclassification"
    plain = LedgerAccount.objects.create(code="EXP-X", name="Rent", type="expense")
    other_entry = spend(owner_client, accounts["hdfc"], "7.00")
    with pytest.raises(reclassification.WrongReclassification):
        reclassification.reclassify(other_entry, 1, plain.id, "test", owner, ctx)
