"""T111, T102 and friends: rewards, cycle, add-on cards and who sees what, disputes, continuity."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.cards.application import dto, public
from pfm.identity.application.membership import actor_for
from tests.integration.cards.conftest import call, make_card, record, spend, summary, vault_document

pytestmark = pytest.mark.django_db
D = Decimal


def test_rewards_chain_expiry_and_estimated_value(owner_client, card) -> None:
    assert call(owner_client, "get", f"/cards/{card['id']}/rewards").json()["balance"] is None
    record(
        card,
        "a",
        statement_date=dt.date(2026, 10, 18),
        due_date=dt.date(2026, 11, 7),
        points=dto.PointsLine(100, 50, 0, 0, 150),
    )
    record(
        card,
        "b",
        statement_date=dt.date(2026, 11, 18),
        due_date=dt.date(2026, 12, 7),
        points=dto.PointsLine(
            150, 40, 10, 0, 180, expiring_soon_points=30, expiring_on=dt.date(2026, 12, 20)
        ),
    )
    call(
        owner_client,
        "patch",
        f"/cards/{card['id']}",
        {"point_value": {"amount": "0.25", "currency": "INR"}},
    )
    r = call(owner_client, "get", f"/cards/{card['id']}/rewards").json()
    assert (r["balance"], r["expiring_soon"], r["expiring_points"], r["flags"]) == (
        180,
        True,
        30,
        [],
    )
    assert (
        r["estimated_value"]["label"] == "estimate"
        and r["estimated_value"]["amount"]["amount"] == "45.00"
    )
    assert [h["closing"] for h in r["history"]] == [180, 150]


def test_broken_chain_is_flagged(owner_client, card) -> None:
    record(
        card,
        "a",
        statement_date=dt.date(2026, 10, 18),
        due_date=dt.date(2026, 11, 7),
        points=dto.PointsLine(100, 50, 0, 0, 150),
    )
    record(
        card,
        "b",
        statement_date=dt.date(2026, 11, 18),
        due_date=dt.date(2026, 12, 7),
        points=dto.PointsLine(140, 10, 0, 0, 999),
    )
    r = call(owner_client, "get", f"/cards/{card['id']}/rewards").json()
    assert (
        set(r["flags"]) == {"points_chain_broken", "points_not_continuous"}
        and r["estimated_value"] is None
    )


def test_profile_changes(owner_client, card) -> None:
    done = call(
        owner_client,
        "patch",
        f"/cards/{card['id']}",
        {"variant": "Elite", "point_value": {"amount": "0.5", "currency": "INR"}},
    )
    assert (
        done.status_code == 200
        and done.json()["variant"] == "Elite"
        and done.json()["point_value"]["amount"] == "0.50"
    )
    assert (
        call(
            owner_client,
            "patch",
            f"/cards/{card['id']}",
            {"point_value": {"amount": "-1", "currency": "INR"}},
        ).status_code
        == 422
    )
    assert (
        call(owner_client, "patch", f"/cards/{card['id']}", {"point_value": None}).json()[
            "point_value"
        ]
        is None
    )
    refused = call(
        owner_client, "patch", f"/cards/{card['id']}", {"card_number": "4111111111111111"}
    )
    assert refused.status_code == 400


def test_cycle_proposal_is_not_applied_until_confirmed(owner_client, card) -> None:
    url = f"/cards/{card['id']}/cycle"
    assert call(owner_client, "get", url).json() == {
        "current": None,
        "proposal": None,
        "next": None,
    }
    record(card, "a", statement_date=dt.date(2026, 9, 18), due_date=dt.date(2026, 10, 8))
    record(card, "b", statement_date=dt.date(2026, 10, 18), due_date=dt.date(2026, 11, 7))
    data = call(owner_client, "get", url).json()
    assert data["proposal"] == {
        "statement_day": 18,
        "due_days": 20,
        "fact_status": "inferred",
        "needs_confirmation": True,
    }
    assert data["next"] is None
    done = call(
        owner_client,
        "post",
        url,
        {
            "effective_from": "2026-09-01",
            "statement_day": 18,
            "due_days": 20,
            "confirm_proposal": True,
        },
    )
    assert done.status_code == 201 and done.json()["current"]["status"] == "confirmed"
    assert (
        done.json()["next"]["statement_date"] == "2026-12-18"
        and done.json()["next"]["label"] == "expected"
    )
    assert (
        call(
            owner_client,
            "post",
            url,
            {"effective_from": "2026-09-01", "statement_day": 18, "due_days": 20},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "post",
            url,
            {"effective_from": "2026-10-01", "statement_day": 40, "due_days": 20},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "post",
            url,
            {"effective_from": "2026-10-01", "statement_day": 5, "due_days": 99},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client,
            "post",
            url,
            {
                "effective_from": "2026-10-01",
                "statement_day": 5,
                "due_days": 9,
                "monthly_rate": "-1",
            },
        ).status_code
        == 422
    )


def test_add_on_holder_sees_the_whole_card_and_edits_only_their_lines(
    owner_client, card, profile, spouse, folks
) -> None:
    client, person = spouse
    assert call(client, "get", f"/cards/{card['id']}").status_code == 404  # not visible yet
    made = call(
        owner_client,
        "post",
        f"/cards/{card['id']}/add-ons",
        {"holder_person_id": str(person), "last4": "9988"},
    )
    assert made.status_code == 201, made.json()
    assert (
        call(
            owner_client,
            "post",
            f"/cards/{card['id']}/add-ons",
            {"holder_person_id": str(person), "last4": "9988"},
        ).status_code
        == 409
    )
    assert (
        call(
            owner_client,
            "post",
            f"/cards/{card['id']}/add-ons",
            {"holder_person_id": str(person), "last4": "99x8"},
        ).status_code
        == 422
    )
    assert call(client, "get", f"/cards/{card['id']}").status_code == 200  # the whole card
    mine = spend(owner_client, card, "2026-11-10", "100.00", "Owner lunch")
    theirs = spend(owner_client, card, "2026-11-11", "300.00", "Spouse shoes")
    public.record_statement(
        uuid.UUID(card["id"]),
        summary(),
        dto.DocumentRef(vault_document("a")),
        [],
        [
            dto.LineHolder(uuid.UUID(mine["id"])),
            dto.LineHolder(uuid.UUID(theirs["id"]), last4="9988"),
        ],
    )
    listing = call(client, "get", f"/cards/{card['id']}/add-ons").json()
    assert {s["name"]: s["spent"]["amount"] for s in listing["spends_by_holder"]}[
        "Asha"
    ] == "300.00"
    assert [a["last4"] for a in listing["add_ons"]] == ["9988"]
    # the add-on holder may mark a dispute on their own line only
    assert (
        call(
            client,
            "post",
            f"/cards/{card['id']}/disputes",
            {"entry_id": theirs["id"], "note": "Not mine"},
        ).status_code
        == 201
    )
    refused = call(client, "post", f"/cards/{card['id']}/disputes", {"entry_id": mine["id"]})
    assert refused.status_code == 403
    assert (
        call(
            client,
            "put",
            f"/cards/{card['id']}/line-types/{mine['id']}",
            {"charge_type": "other_fee"},
        ).status_code
        == 403
    )
    assert (
        call(
            client,
            "put",
            f"/cards/{card['id']}/line-types/{theirs['id']}",
            {"charge_type": "other_fee"},
        ).status_code
        == 200
    )
    assert (
        call(
            client,
            "post",
            f"/cards/{card['id']}/add-ons",
            {"holder_person_id": str(person), "last4": "1111"},
        ).status_code
        == 403
    )
    # closing the add-on removes the whole-card view
    add_on = made.json()["id"]
    closed = call(owner_client, "post", f"/cards/{card['id']}/add-ons/{add_on}/close")
    assert closed.status_code == 200 and closed.json()["active"] is False
    assert (
        call(owner_client, "post", f"/cards/{card['id']}/add-ons/{add_on}/close").status_code == 409
    )
    assert (
        call(owner_client, "post", f"/cards/{card['id']}/add-ons/{uuid.uuid4()}/close").status_code
        == 404
    )
    assert call(client, "get", f"/cards/{card['id']}").status_code == 404


def test_disputes_keep_the_amount_owed_until_reversed(owner_client, card) -> None:
    charge = spend(owner_client, card, "2026-11-10", "500.00", "Doubtful merchant")
    url = f"/cards/{card['id']}/disputes"
    made = call(owner_client, "post", url, {"entry_id": charge["id"]})
    assert made.status_code == 201
    assert call(owner_client, "post", url, {"entry_id": charge["id"]}).status_code == 409
    assert call(owner_client, "post", url, {"entry_id": str(uuid.uuid4())}).status_code == 422
    owed = call(owner_client, "get", f"/cards/{card['id']}").json()["owed"]["total"]["amount"]
    assert owed == "500.00"
    did = made.json()["id"]
    assert call(owner_client, "patch", f"{url}/{did}", {"state": "reversed"}).status_code == 422
    from tests.integration.cards.conftest import tx

    credit = tx(
        owner_client,
        "income",
        "2026-11-20",
        "500.00",
        to_account_id=card["ledger_account_id"],
        description="Merchant reversal",
    )
    done = call(
        owner_client,
        "patch",
        f"{url}/{did}",
        {"state": "reversed", "reversal_entry_id": credit["id"], "note": "Refunded"},
    )
    assert done.status_code == 200 and done.json()["state"] == "reversed"
    assert call(owner_client, "patch", f"{url}/{did}", {"state": "rejected"}).status_code == 409
    assert (
        call(owner_client, "patch", f"{url}/{uuid.uuid4()}", {"state": "rejected"}).status_code
        == 404
    )
    other = spend(owner_client, card, "2026-11-11", "10.00")
    second = call(owner_client, "post", url, {"entry_id": other["id"]}).json()["id"]
    assert (
        call(owner_client, "patch", f"{url}/{second}", {"state": "rejected"}).json()["state"]
        == "rejected"
    )
    assert len(call(owner_client, "get", url).json()["results"]) == 2


def test_a_replacement_card_carries_on_from_the_old_one(owner_client, folks, household) -> None:
    from pfm.audit.application.services import SYSTEM
    from pfm.cards.application import continuity

    old = make_card(owner_client, folks, "Old", "1111")
    new = make_card(owner_client, folks, "New", "2222")
    call(
        owner_client,
        "post",
        f"/cards/{old['id']}/cycle",
        {"effective_from": "2026-04-01", "statement_day": 10, "due_days": 15},
    )
    actor = actor_for(household["owner"].pk)
    done = continuity.replace(actor, SYSTEM, uuid.UUID(new["id"]), uuid.UUID(old["id"]))
    assert done.predecessor.account_id == uuid.UUID(old["id"])
    cycle = call(owner_client, "get", f"/cards/{new['id']}/cycle").json()
    assert cycle["current"] is None  # a proposal waits for confirmation
    assert (
        call(owner_client, "get", f"/cards/{new['id']}").json()["predecessor_account_id"]
        == old["id"]
    )
    from pfm.common.problems import Conflict, Problem

    with pytest.raises(Conflict):
        continuity.replace(actor, SYSTEM, uuid.UUID(new["id"]), uuid.UUID(old["id"]))
    with pytest.raises(Problem):
        continuity.replace(actor, SYSTEM, uuid.UUID(old["id"]), uuid.UUID(old["id"]))


def test_holders_of_a_card_are_read_from_the_account(owner_client, card, folks) -> None:
    data = call(owner_client, "get", f"/cards/{card['id']}").json()
    assert [h["person_id"] for h in data["holders"]] == [str(folks["owner"])]
    assert data["holders"][0]["legal_pct"].startswith("100")
