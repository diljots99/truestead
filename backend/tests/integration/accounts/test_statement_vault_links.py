"""T055: accounts register their document link targets."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.accounts.application import link_targets
from pfm.documents.application import links, targets

pytestmark = pytest.mark.django_db


def test_both_kinds_are_registered_and_registration_is_idempotent() -> None:
    assert {"financial_account", "statement"} <= set(targets.kinds())
    link_targets.register_all()


def test_the_targets_answer_for_an_account_and_a_statement(
    owner_client: Any, member: Any, register: Any, accounts: dict[str, Any]
) -> None:
    import uuid

    from tests.integration.accounts.conftest import post

    created = register().json()
    account_id = uuid.UUID(created["id"])
    statement = post(
        owner_client,
        "/statements",
        {
            "account_id": created["id"],
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "opening_balance": {"amount": "1.00", "currency": "INR"},
            "closing_balance": {"amount": "2.00", "currency": "INR"},
        },
    )
    assert statement.status_code == 201, statement.content
    statement_id = uuid.UUID(statement.json()["id"])
    account_target, statement_target = targets.get("financial_account"), targets.get("statement")
    assert account_target.exists(account_id) and not account_target.exists(uuid.uuid4())
    assert account_target.labels([account_id])[account_id] == "HDFC Savings"
    assert statement_target.exists(statement_id) and not statement_target.exists(uuid.uuid4())
    assert "HDFC Savings" in statement_target.labels([statement_id])[statement_id]
    from pfm.identity.application.membership import actor_for

    owner = actor_for(owner_client.handler._force_user.pk)
    assert account_target.visible_to(owner, [account_id]) == {account_id}
    assert statement_target.visible_to(owner, [statement_id]) == {statement_id}
    client, _ = member
    member_actor = actor_for(client.handler._force_user.pk)
    assert account_target.visible_to(member_actor, [account_id]) == set()
    assert statement_target.visible_to(member_actor, [statement_id]) == set()
    assert links.links_for_document  # the vault reads labels through these targets
