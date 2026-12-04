"""T067, T068: matching on posted payments, partial and over payments, reversal, un-match."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.ledger.application import obligation_port as ledger
from tests.integration.obligations.conftest import call, new_obligation, spend

pytestmark = pytest.mark.django_db


def first_occurrence(client: Any, obligation_id: str) -> dict[str, Any]:
    r = call(client, "get", f"/obligations/{obligation_id}/occurrences")
    assert r.status_code == 200, r.json()
    return r.json()["items"][0]  # type: ignore[no-any-return]


def detail(client: Any, occurrence_id: str) -> dict[str, Any]:
    r = call(client, "get", f"/occurrences/{occurrence_id}")
    assert r.status_code == 200, r.json()
    return r.json()  # type: ignore[no-any-return]


def test_exact_payment_is_matched_automatically(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    assert occ["status"] == "expected"
    spend(owner_client, bank, "2026-11-30", "1200.00")
    d = detail(owner_client, occ["id"])
    assert d["status"] == "paid"
    assert len(d["matches"]) == 1 and d["matches"][0]["how"] == "auto"
    assert d["matches"][0]["amount"]["amount"] == "1200.00"


def test_partial_then_remaining_payment(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    spend(owner_client, bank, "2026-11-29", "500.00")
    d = detail(owner_client, occ["id"])
    assert d["status"] == "expected" and d["proposals"]  # a partial is proposed, not forced
    accept = call(owner_client, "post", f"/match-proposals/{d['proposals'][0]['id']}/accept")
    assert accept.status_code == 201, accept.json()
    d = detail(owner_client, occ["id"])
    assert (d["status"], d["remainder"]["amount"]) == ("partly_paid", "700.00")
    spend(owner_client, bank, "2026-11-30", "700.00")
    assert detail(owner_client, occ["id"])["status"] == "paid"


def test_overpayment_leaves_a_credit_that_can_be_assigned(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    spend(owner_client, bank, "2026-11-29", "1500.00")
    d = detail(owner_client, occ["id"])
    assert d["proposals"], d
    call(owner_client, "post", f"/match-proposals/{d['proposals'][0]['id']}/accept")
    credits = call(owner_client, "get", "/payment-credits").json()
    assert len(credits) == 1 and credits[0]["amount"]["amount"] == "300.00"
    occs = call(owner_client, "get", f"/obligations/{ob['id']}/occurrences").json()["items"]
    nxt = next(o for o in occs if o["id"] != occ["id"])
    assigned = call(
        owner_client,
        "post",
        f"/payment-credits/{credits[0]['id']}/assign",
        {"occurrence_id": nxt["id"]},
    )
    assert assigned.status_code == 200 and assigned.json()["state"] == "assigned"
    assert detail(owner_client, nxt["id"])["status"] in ("partly_paid", "expected")


def test_unmatch_restores_the_open_state_and_a_second_unmatch_is_idempotent(
    owner_client, folks, bank
) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    spend(owner_client, bank, "2026-11-30", "1200.00")
    match_id = detail(owner_client, occ["id"])["matches"][0]["id"]
    r = call(owner_client, "delete", f"/matches/{match_id}")
    assert r.status_code == 200 and r.json()["state"] == "voided"
    assert detail(owner_client, occ["id"])["status"] == "expected"
    assert call(owner_client, "delete", f"/matches/{match_id}").status_code == 200


def test_reversing_the_payment_voids_the_match(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    occ = first_occurrence(owner_client, ob["id"])
    paid = spend(owner_client, bank, "2026-11-30", "1200.00")
    assert detail(owner_client, occ["id"])["status"] == "paid"
    r = call(owner_client, "post", f"/entries/{paid['id']}/corrections", {"reason": "wrong amount"})
    assert r.status_code == 201, r.json()
    assert detail(owner_client, occ["id"])["status"] == "expected"


def test_manual_link_and_double_allocation_refused(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="Landlord")
    occ = first_occurrence(owner_client, ob["id"])
    paid = spend(owner_client, bank, "2026-11-30", "1200.00", "Transfer to someone")
    line = ledger.outgoing_lines_for_entry(uuid.UUID(paid["id"]))[0]
    body = {
        "entry_id": paid["id"],
        "line_id": str(line.line_id),
        "amount": {"amount": "1200.00", "currency": "INR"},
    }
    r = call(owner_client, "post", f"/occurrences/{occ['id']}/matches", body)
    assert r.status_code == 201, r.json()
    assert r.json()["how"] == "manual"
    again = call(owner_client, "post", f"/occurrences/{occ['id']}/matches", body)
    assert again.status_code == 409, again.json()


def test_ambiguous_payment_yields_proposals_not_a_match(owner_client, folks, bank) -> None:
    a = new_obligation(owner_client, folks, payee="Rent Flat A")
    b = new_obligation(owner_client, folks, payee="Rent Flat B")
    spend(owner_client, bank, "2026-11-30", "1200.00", "Rent Flat")
    props = call(owner_client, "get", "/match-proposals").json()["items"]
    assert len(props) >= 2 and props[0]["ambiguity_group"] == props[1]["ambiguity_group"]
    assert not detail(owner_client, first_occurrence(owner_client, a["id"])["id"])["matches"]
    r = call(owner_client, "post", f"/match-proposals/{props[0]['id']}/reject")
    assert r.status_code == 204
    assert b["id"]
