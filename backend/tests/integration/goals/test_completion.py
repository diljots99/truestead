"""Achievement, spending, abandoning and the archived outcome."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.goals.application.ports import ExpenseEntry
from pfm.goals.application.services import completion
from pfm.goals.infrastructure import models as m
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)
GHOST = uuid.uuid4()


def entry(fakes: Any, amount: str = "90000.00") -> uuid.UUID:
    eid = uuid.uuid4()
    fakes.entries.items[eid] = ExpenseEntry(eid, Decimal(amount), dt.date(2026, 11, 20))
    return eid


def spend(client: Any, gid: str, body: dict[str, Any], key: str) -> Any:
    return client.post(f"{G}/{gid}/spent", body, format="json", HTTP_IDEMPOTENCY_KEY=key)


def test_achievement_is_fact_and_notifies_once(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("100000.00", shares={who: Decimal("100000")})
    goal = make(owner_client, "ach")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="a1",
    )  # fmt: skip
    gid = uuid.UUID(goal["id"])
    assert completion.evaluate_goal(gid) is True
    assert completion.evaluate_goal(gid) is False  # already achieved
    assert completion.evaluate_goal(uuid.uuid4()) is False
    assert [n[1] for n in fakes.notifier.sent] == ["goal_achieved"]
    assert AuditRecord.objects.filter(object_id=gid, action="goals.achieved").count() == 1
    # the balance later drops: still achieved, and progress says it fell below
    fakes.accounts.items[acct] = fakes.accounts.items[acct].__class__(
        **{**fakes.accounts.items[acct].__dict__, "value_inr": Decimal("10"),
           "shares": {who: Decimal("10")}}
    )  # fmt: skip
    progress = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert progress["below_target_since_achievement"] is True
    assert owner_client.get(f"{G}/{goal['id']}").json()["status"] == "achieved"


def test_not_reached_unknown_target_and_sweep(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("10.00", shares={who: Decimal("10")})
    goal = make(owner_client, "nr")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="n1",
    )  # fmt: skip
    assert completion.evaluate_goal(uuid.UUID(goal["id"])) is False
    assert completion.evaluate_all() == 0
    ef = make(owner_client, "nr2", type="emergency_fund", emergency_months=6, target_amount=None)
    from pfm.goals.application import ports as p

    fakes.essential.result = p.Unavailable()
    assert completion.evaluate_goal(uuid.UUID(ef["id"])) is False


def test_spent_validation_and_outcome(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("500.00", shares={who: Decimal("500")})
    goal = make(owner_client, "sv")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="s0",
    )  # fmt: skip
    e1, e2 = entry(fakes), entry(fakes, "100.00")
    gid = goal["id"]
    assert spend(owner_client, gid, {"spent_on": "2027-01-01", "entries": [{"entry_id": str(e1)}]},
                 "s1").status_code == 422  # future  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20",
                 "entries": [{"entry_id": str(e1)}, {"entry_id": str(e1)}]}, "s2").status_code == 422  # noqa: E501  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20",
                 "entries": [{"entry_id": str(GHOST)}]}, "s3").status_code == 422  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20", "entries": [
        {"entry_id": str(e2), "amount": "500.00"}]}, "s4").status_code == 422  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20", "entries": [
        {"entry_id": str(e2), "amount": "abc"}]}, "s5").status_code == 422  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20", "entries": [
        {"entry_id": str(e2), "amount": "0"}]}, "s6").status_code == 422  # fmt: skip
    assert spend(owner_client, gid, {"spent_on": "2026-11-20", "entries": ["x"]},
                 "s7").status_code == 422  # fmt: skip
    ok = spend(
        owner_client,
        gid,
        {"spent_on": "2026-11-20", "entries": [{"entry_id": str(e2), "amount": "60.00"}]},
        "s8",
    )
    assert ok.status_code == 200, ok.content
    out = owner_client.get(f"{G}/{gid}/outcome").json()
    assert out["kind"] == "spent" and out["saved"]["amount"] == "500.00"
    assert m.GoalSource.objects.get(goal_id=gid).end_reason == "goal_spent"
    assert (
        spend(
            owner_client, gid, {"spent_on": "2026-11-20", "entries": [{"entry_id": str(e2)}]}, "s9"
        ).status_code
        == 409
    )  # closed
    other = make(owner_client, "sv2")
    again = spend(
        owner_client,
        other["id"],
        {"spent_on": "2026-11-20", "entries": [{"entry_id": str(e2)}]},
        "s10",
    )
    assert again.status_code == 409, again.content
    assert owner_client.get(f"{G}/{other['id']}/outcome").status_code == 404


def test_abandon_releases_earmarks(owner_client: Any, fakes: Any, member: Any) -> None:
    who = owner_person()
    acct = fakes.account("500.00", shares={who: Decimal("500")})
    goal = make(owner_client, "ab")
    owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": "100.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="e1",
    )  # fmt: skip
    client, _ = member
    assert client.post(f"{G}/{goal['id']}/abandon", format="json",
                       HTTP_IDEMPOTENCY_KEY="no").status_code == 404  # fmt: skip
    r = owner_client.post(f"{G}/{goal['id']}/abandon", format="json", HTTP_IDEMPOTENCY_KEY="e2")
    assert r.status_code == 200
    assert m.Earmark.objects.get(goal_id=goal["id"]).ended_on == DAY
    assert owner_client.get(f"{G}/{goal['id']}/outcome").json()["kind"] == "abandoned"
    # a closed goal's name is free again and it leaves the default list
    assert [g["id"] for g in owner_client.get(G).json()["items"]] == []
    assert len(owner_client.get(f"{G}?status=abandoned").json()["items"]) == 1


def test_shared_goal_member_cannot_close(owner_client: Any, member: Any, fakes: Any) -> None:
    client, _ = member
    goal = make(owner_client, "sh", shared=True)
    assert client.post(f"{G}/{goal['id']}/abandon", format="json",
                       HTTP_IDEMPOTENCY_KEY="x").status_code == 403  # fmt: skip
