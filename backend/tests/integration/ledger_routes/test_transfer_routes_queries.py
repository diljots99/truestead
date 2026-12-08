"""The transfer lists cost a fixed number of queries, however long the ledger and the lists are."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount, TransferMatch, TransferProposal
from tests.support.volume_transfers import seed_transfer_volume

pytestmark = pytest.mark.django_db

# per-request floor (session, user, membership, household) plus a handful of reads
MAX_QUERIES = 25
ROWS = 30


@pytest.fixture
def volume(pair: dict[str, Any]) -> dict[str, FinancialAccount]:
    out = FinancialAccount.objects.get(ledger_account_id=pair["out"])
    inn = FinancialAccount.objects.get(ledger_account_id=pair["in"])
    seed_transfer_volume(out, inn, matches=ROWS, proposals=ROWS, outside=ROWS, spending=400)
    return {"out": out, "in": inn}


def test_transfer_matches_do_not_query_per_match(
    owner_client: APIClient, volume: Any, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get("/api/v1/transfer-matches")
    rows = response.json()["results"]
    assert response.status_code == 200 and len(rows) == ROWS
    first = rows[0]
    assert first["outflow"]["direction"] == "out" and first["inflow"]["direction"] == "in"
    assert first["outflow"]["account"]["nickname"] == "HDFC Savings"
    assert first["outflow"]["entry_date"] and first["outflow"]["amount"]["currency"] == "INR"
    assert first["outflow"]["description"].startswith("match out")


def test_unlinked_matches_and_filters_still_apply(owner_client: APIClient, volume: Any) -> None:
    TransferMatch.objects.filter(id__in=TransferMatch.objects.values("id")[:4]).update(
        state="unlinked"
    )
    unlinked = owner_client.get("/api/v1/transfer-matches?state=unlinked").json()["results"]
    assert len(unlinked) == 4
    auto = owner_client.get("/api/v1/transfer-matches?method=auto&reviewed=false").json()
    assert len(auto["results"]) == ROWS - 4


def test_outside_transfers_do_not_query_per_entry(
    owner_client: APIClient, volume: Any, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get("/api/v1/outside-transfers")
    rows = response.json()["results"]
    assert response.status_code == 200 and len(rows) == ROWS
    assert {r["direction"] for r in rows} == {"out"}
    assert {r["current_classification"] for r in rows} == {"one_sided_transfer"}


def test_open_proposals_read_only_their_own_lines(
    owner_client: APIClient, volume: Any, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get("/api/v1/transfer-proposals")
    rows = response.json()["results"]
    assert response.status_code == 200 and len(rows) == ROWS
    assert all(r["state"] == "open" and r["competing_proposal_ids"] == [] for r in rows)
    assert rows[0]["outflow"]["current_classification"] == "expense"
    assert rows[0]["inflow"]["current_classification"] == "income"


def test_proposals_that_share_a_line_list_each_other_in_list_order(
    owner_client: APIClient, volume: Any
) -> None:
    mine = list(TransferProposal.objects.order_by("-created_at", "id"))
    twin = TransferProposal.objects.create(
        outflow_line_id=mine[0].outflow_line_id,
        inflow_line_id=mine[1].inflow_line_id,
        outflow_account=volume["out"],
        inflow_account=volume["in"],
        reasons=[],
    )
    rows = {r["id"]: r for r in owner_client.get("/api/v1/transfer-proposals").json()["results"]}
    assert rows[str(twin.id)]["competing_proposal_ids"] == sorted(
        [str(mine[0].id), str(mine[1].id)],
        key=[r for r in rows].index,
    )
    assert rows[str(mine[0].id)]["competing_proposal_ids"] == [str(twin.id)]


def test_settled_proposals_are_listed_without_candidates(
    owner_client: APIClient, volume: Any
) -> None:
    TransferProposal.objects.update(state="dismissed")
    rows = owner_client.get("/api/v1/transfer-proposals?state=dismissed").json()["results"]
    assert len(rows) == ROWS
    assert rows[0]["outflow"]["entry_id"] is None  # only the account is known


def test_a_member_who_holds_neither_account_sees_no_matches(volume: Any, household: Any) -> None:
    from pfm.accounts.application import transfers
    from pfm.common.problems import NotVisible
    from pfm.identity.application.membership import actor_for, add_member
    from tests.conftest import make_user

    user = make_user("nobody@example.test")
    add_member(user, "Nobody")
    actor = actor_for(user.pk)
    assert transfers.list_matches(actor, method=None, reviewed=None, state="linked") == []
    with pytest.raises(NotVisible):
        transfers.match_json(actor, TransferMatch.objects.first())
