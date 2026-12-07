"""Edge paths: unknown sources, personal goals of others, races, prompts, flow ports."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError

from pfm.goals.application import ports as p
from pfm.goals.application.audit import SYSTEM
from pfm.goals.application.context import Caller
from pfm.goals.application.services import goals as goal_service
from pfm.goals.application.services import sources
from pfm.goals.infrastructure import models as m
from pfm.goals.infrastructure.fixture_ports import FakeFlows
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)
MONEY = {"amount": "5000.00", "currency": "INR"}


def link(client: Any, goal: Any, acct: Any, key: str) -> Any:
    return client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY=key,
    )  # fmt: skip


def test_unknown_source_projection_and_unknown_target(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account(None, shares={who: Decimal(0)})
    goal = make(owner_client, "up")
    link(owner_client, goal, acct, "up1")
    assert owner_client.get(f"{G}/{goal['id']}/projection").status_code == 200
    fund = make(owner_client, "uf", type="emergency_fund", emergency_months=3, target_amount=None)
    etag = owner_client.get(f"{G}/{fund['id']}")["ETag"]
    owner_client.patch(
        f"{G}/{fund['id']}", {"target_date": "2027-06-01"}, format="json", HTTP_IF_MATCH=etag
    )
    fakes.essential.result = p.Unavailable()
    body = owner_client.get(f"{G}/{fund['id']}/projection").json()
    assert body["status"]["status"] == "unknown" and body["projections"] == []
    over = owner_client.get(f"{G}/overview").json()
    assert over
    summary = owner_client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary")
    assert summary.status_code == 200


def test_owner_cannot_link_to_a_members_personal_goal(
    owner_client: Any, member: Any, fakes: Any
) -> None:
    client, row = member
    mine = client.post(
        G, {"name": "P", "type": "custom", "scope": "personal", "target_amount": MONEY,
            "target_date": "2028-01-01"}, format="json", HTTP_IDEMPOTENCY_KEY="pg1",
    ).json()  # fmt: skip
    acct = fakes.account("10.00", shares={owner_person(): Decimal(10)})
    assert link(owner_client, mine, acct, "pg2").status_code == 404
    assert row is not None
    put = owner_client.put(f"{G}/{mine['id']}/return-overrides", [], format="json")
    assert put.status_code == 200


def test_race_on_link_is_a_conflict(
    owner_client: Any, fakes: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    who = owner_person()
    acct = fakes.account("10.00", shares={who: Decimal(10)})
    goal = make(owner_client, "race")

    def boom(*a: Any, **k: Any) -> Any:
        raise IntegrityError("duplicate")

    monkeypatch.setattr(m.GoalSource.objects, "create", boom)
    assert link(owner_client, goal, acct, "race1").status_code == 409


def test_prompts_and_member_resolution(owner_client: Any, member: Any, fakes: Any) -> None:
    client, row = member
    who = owner_person()
    acct = fakes.account("10.00", shares={who: Decimal(10)})
    goal = make(owner_client, "pm", shared=True)
    link(owner_client, goal, acct, "pm1")
    sources.end_for_closed_account(acct, DAY)
    prompt = m.GoalSourcePrompt.objects.get(goal_id=goal["id"])
    assert (
        client.post(
            f"{G}/prompts/{prompt.id}/resolve", {"resolution": "dismissed"}, format="json"
        ).status_code
        == 403
    )
    owner = Caller(who, True, SYSTEM)
    assert len(sources.prompts(owner)) == 1
    owner_client.post(
        f"{G}/prompts/{prompt.id}/resolve", {"resolution": "dismissed"}, format="json"
    )
    assert sources.prompts(owner) == [] and len(sources.prompts(owner, include_resolved=True)) == 1
    assert row is not None


def test_reconcile_with_unavailable_port_and_ended_sources_listing(
    owner_client: Any, fakes: Any
) -> None:
    who = owner_person()
    acct = fakes.account("10.00", shares={who: Decimal(10)})
    goal = make(owner_client, "ru")
    link(owner_client, goal, acct, "ru1")
    fakes.accounts.unavailable = True
    sources.reconcile(m.Goal.objects.get(id=goal["id"]), DAY)
    fakes.accounts.unavailable = False
    sid = owner_client.get(f"{G}/{goal['id']}/sources").json()[0]["id"]
    owner_client.post(f"{G}/{goal['id']}/sources/{sid}/unlink")
    assert owner_client.get(f"{G}/{goal['id']}/sources").json() == []
    assert len(owner_client.get(f"{G}/{goal['id']}/sources?include_ended=1").json()) == 1


def test_goal_service_edges(owner_client: Any, member: Any, fakes: Any) -> None:
    import datetime

    owner = Caller(owner_person(), True, SYSTEM)
    assert goal_service._date(datetime.date(2027, 1, 1)) == datetime.date(2027, 1, 1)
    goal = make(owner_client, "ge")
    from pfm.common.problems import Problem

    with pytest.raises(Problem):
        goal_service.update_goal(owner, uuid.UUID(goal["id"]), None, {"bogus": 1})
    etag = owner_client.get(f"{G}/{goal['id']}")["ETag"]
    bad = owner_client.patch(
        f"{G}/{goal['id']}", {"inflation_rate": "-0.2"}, format="json", HTTP_IF_MATCH=etag
    )
    assert bad.status_code == 422
    personal = owner_client.post(
        G, {"name": "Mine", "type": "custom", "scope": "personal", "target_amount": MONEY,
            "target_date": "2028-01-01"}, format="json", HTTP_IDEMPOTENCY_KEY="ge2",
    ).json()  # fmt: skip
    tag = owner_client.get(f"{G}/{personal['id']}")["ETag"]
    shared = owner_client.patch(
        f"{G}/{personal['id']}", {"shared": True}, format="json", HTTP_IF_MATCH=tag
    )
    assert shared.status_code == 403
    fund = make(owner_client, "ge3", type="emergency_fund", emergency_months=3, target_amount=None)
    tag = owner_client.get(f"{G}/{fund['id']}")["ETag"]
    renamed = owner_client.patch(
        f"{G}/{fund['id']}", {"name": "Safety"}, format="json", HTTP_IF_MATCH=tag
    )
    assert renamed.status_code == 200
    other = make(owner_client, "ge4")
    order = [g["id"] for g in owner_client.get(G).json()["items"]]
    assert owner_client.post(f"{G}/reorder", {"goal_ids": order}, format="json").status_code == 204
    assert other and not owner_client.get(f"{G}/{goal['id']}").json().get("shared")


def test_member_sees_only_own_rows_on_shared_goal(
    owner_client: Any, member: Any, fakes: Any
) -> None:
    client, row = member
    acct = fakes.account("500.00", shares={row.person_id: Decimal(500)})
    goal = make(owner_client, "mr", shared=True)
    m.GoalSource.objects.create(
        goal_id=goal["id"], source_kind="account", source_id=acct, linked_by=row.person_id,
        linked_on=dt.date(2026, 5, 10),
    )  # fmt: skip
    fakes.flows.accounts[acct] = {"2026-10": p.Flow(Decimal(50)), "2026-09": p.Flow(Decimal(50))}
    body = client.get(f"{G}/{goal['id']}/contributions").json()
    assert body["months"]
    assert all(
        {b["person_id"] for b in mo["by_member"]} <= {str(row.person_id)} for mo in body["months"]
    )


def test_fake_holding_flows() -> None:
    flows = FakeFlows()
    assert flows.holding_flows([uuid.UUID(int=1)], ["2026-11"]) == {uuid.UUID(int=1): {}}
    flows.unavailable = True
    assert isinstance(flows.holding_flows([], []), p.Unavailable)


def test_member_cannot_unlink_or_override_on_someone_elses_goal(
    owner_client: Any, member: Any, fakes: Any
) -> None:
    client, _ = member
    acct = fakes.account("10.00", shares={owner_person(): Decimal(10)})
    goal = make(owner_client, "nu", shared=True)
    link(owner_client, goal, acct, "nu1")
    sid = owner_client.get(f"{G}/{goal['id']}/sources").json()[0]["id"]
    assert client.post(f"{G}/{goal['id']}/sources/{sid}/unlink").status_code == 403
    put = client.put(f"{G}/{goal['id']}/return-overrides", [], format="json")
    assert put.status_code == 403


def test_earmark_on_an_achieved_goal_has_no_figure_row(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("100000.00", shares={who: Decimal(100000)})
    goal = make(owner_client, "ach2")
    em = owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": "100000.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="ach21",
    ).json()  # fmt: skip
    from pfm.goals.application.services import completion

    assert completion.evaluate_goal(uuid.UUID(goal["id"])) is True
    got = owner_client.get(f"{G}/{goal['id']}/earmarks").json()
    assert [e["id"] for e in got] == [em["id"]]
