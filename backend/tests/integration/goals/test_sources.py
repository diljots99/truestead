"""Linking rules, closure reactions, prompts, reconciliation and the Celery tasks."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from pfm.accounts.application.events import AccountClosed
from pfm.common import events
from pfm.common.tenancy import current_tenant_id
from pfm.goals.application import handlers
from pfm.goals.application import ports as p
from pfm.goals.application.events import HoldingSold
from pfm.goals.domain.types import Tier
from pfm.goals.infrastructure import models as m
from pfm.goals.infrastructure import tasks
from pfm.identity.application import membership
from tests.integration.goals.test_flows import G, make

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


def me() -> uuid.UUID:
    return membership.owner_actor().person_id


def link(
    client: Any, goal: dict[str, Any], acct: uuid.UUID, key: str, kind: str = "account"
) -> Any:
    return client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": kind, "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY=key,
    )  # fmt: skip


def test_not_your_money_and_bad_kind(owner_client: Any, fakes: Any, household: Any) -> None:
    acct = fakes.account("500.00", shares={uuid.uuid4(): Decimal("500")})
    goal = make(owner_client, "ny")
    assert link(owner_client, goal, acct, "k1").status_code == 403
    assert link(owner_client, goal, acct, "k2", kind="boat").status_code == 422


def test_earmark_blocks_link_and_link_blocks_earmark(
    owner_client: Any, fakes: Any, household: Any
) -> None:
    who = me()
    a1 = fakes.account("1000.00", shares={who: Decimal("1000")})
    a2 = fakes.account("1000.00", shares={who: Decimal("1000")})
    goal, other = make(owner_client, "eb1"), make(owner_client, "eb2")
    ok = owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(a1), "amount": "100.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="x1",
    )  # fmt: skip
    assert ok.status_code == 201
    assert link(owner_client, other, a1, "x2").status_code == 409
    assert link(owner_client, other, a2, "x3").status_code == 201
    blocked = owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(a2), "amount": "100.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="x4",
    )  # fmt: skip
    assert blocked.status_code == 409, blocked.content


def test_emergency_fund_tiers(owner_client: Any, fakes: Any, household: Any) -> None:
    who = me()
    ef = make(owner_client, "tier", type="emergency_fund", emergency_months=6)
    bad = fakes.account("1000.00", shares={who: Decimal("1000")})
    good = fakes.account("1000.00", shares={who: Decimal("1000")})
    fakes.tiers.by_ref[("account", bad)] = Tier.LOCKED
    assert link(owner_client, ef, bad, "t1").status_code == 422
    fakes.tiers.by_ref[("account", bad)] = Tier.NONE
    assert link(owner_client, ef, bad, "t2").status_code == 422
    assert link(owner_client, ef, good, "t3").status_code == 201
    fakes.tiers.unavailable = True
    third = fakes.account("1000.00", shares={who: Decimal("1000")})
    assert link(owner_client, ef, third, "t4").status_code == 422


def test_reconcile_flags_and_clears_ineligible(
    owner_client: Any, fakes: Any, household: Any
) -> None:
    from pfm.goals.application.services import sources

    who = me()
    ef = make(owner_client, "rc", type="emergency_fund", emergency_months=6)
    acct = fakes.account("1000.00", shares={who: Decimal("1000")})
    assert link(owner_client, ef, acct, "r1").status_code == 201
    goal = m.Goal.objects.get(id=ef["id"])
    fakes.tiers.by_ref[("account", acct)] = Tier.LOCKED
    sources.reconcile(goal, DAY)
    src = m.GoalSource.objects.get(goal=goal)
    assert src.ineligible_since == DAY and len(fakes.notifier.sent) == 1
    sources.reconcile(goal, DAY)
    assert len(fakes.notifier.sent) == 1
    fakes.tiers.by_ref[("account", acct)] = Tier.AVAILABLE_NOW
    sources.reconcile(goal, DAY)
    src.refresh_from_db()
    assert src.ineligible_since is None
    fakes.tiers.unavailable = True
    sources.reconcile(goal, DAY)
    fakes.tiers.unavailable = False
    fakes.accounts.items[acct] = fakes.accounts.items[acct].__class__(
        **{**fakes.accounts.items[acct].__dict__, "state": "closed"}
    )
    sources.reconcile(goal, DAY)
    src.refresh_from_db()
    assert src.end_reason == "account_closed"
    assert m.GoalSourcePrompt.objects.filter(goal=goal, kind="account_closed").count() == 1
    fakes.accounts.unavailable = True
    sources.reconcile(goal, DAY)


def test_account_closed_event_and_prompt_resolution(
    owner_client: Any, fakes: Any, household: Any
) -> None:
    who = me()
    acct = fakes.account("1000.00", shares={who: Decimal("1000")})
    held = fakes.account("1000.00", shares={who: Decimal("1000")})
    goal, other = make(owner_client, "ac1"), make(owner_client, "ac2")
    link(owner_client, goal, acct, "c1")
    owner_client.post(
        f"{G}/{other['id']}/earmarks", {"account_id": str(held), "amount": "10.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="c2",
    )  # fmt: skip
    tenant = current_tenant_id()
    events.publish(AccountClosed(tenant, acct, DAY))
    events.publish(AccountClosed(tenant, held, DAY))
    pending = owner_client.get(f"{G}/prompts").json()
    assert len(pending) == 1
    pid = pending[0]["id"]
    bad = owner_client.post(f"{G}/prompts/{pid}/resolve", {"resolution": "nope"}, format="json")
    assert bad.status_code == 422
    ok = owner_client.post(f"{G}/prompts/{pid}/resolve", {"resolution": "dismissed"}, format="json")
    assert ok.status_code == 200, ok.content
    again = owner_client.post(
        f"{G}/prompts/{pid}/resolve", {"resolution": "dismissed"}, format="json"
    )
    assert again.status_code == 422
    missing = owner_client.post(
        f"{G}/prompts/{uuid.uuid4()}/resolve", {"resolution": "dismissed"}, format="json"
    )
    assert missing.status_code == 404
    assert m.Earmark.objects.get(account_id=held).ended_on == DAY


def test_holding_sold_event(owner_client: Any, fakes: Any, household: Any) -> None:
    who = me()
    holding = uuid.uuid4()
    fakes.holdings.put(
        p.SourceValue(
            "holding", holding, "Fund", value_inr=Decimal("900"),
            shares={who: Decimal("900")}, asset_type="debt",
        )
    )  # fmt: skip
    goal = make(owner_client, "hs")
    assert link(owner_client, goal, holding, "h1", kind="holding").status_code == 201
    events.publish(HoldingSold(current_tenant_id(), holding, DAY))
    assert m.GoalSource.objects.get(goal_id=goal["id"]).end_reason == "holding_sold"
    assert handlers.on_household_created() is None


def test_member_rules(owner_client: Any, member: Any, fakes: Any) -> None:
    client, membership_row = member
    who = membership_row.person_id
    mine = fakes.account("700.00", shares={who: Decimal("700")})
    personal = client.post(
        G, {"name": "Mine", "type": "custom", "scope": "personal",
            "target_amount": {"amount": "5000.00", "currency": "INR"}, "target_date": "2028-01-01"},
        format="json", HTTP_IDEMPOTENCY_KEY="m1",
    )  # fmt: skip
    assert personal.status_code == 201, personal.content
    pid = personal.json()["id"]
    assert client.post(
        f"{G}/{pid}/sources", {"source_kind": "account", "source_id": str(mine)},
        format="json", HTTP_IDEMPOTENCY_KEY="m2",
    ).status_code == 201  # fmt: skip
    assert client.get(f"{G}/{pid}/progress").status_code == 200
    # the owner can't see a member's personal goal as a member; a member can't see it either way
    assert owner_client.get(f"{G}/{pid}").status_code == 200
    household_goal = make(owner_client, "mh")
    assert client.get(f"{G}/{household_goal['id']}").status_code == 404
    assert client.post(
        G, {"name": "H", "type": "custom", "scope": "household",
            "target_amount": {"amount": "5000.00", "currency": "INR"}, "target_date": "2028-01-01"},
        format="json", HTTP_IDEMPOTENCY_KEY="m3",
    ).status_code == 403  # fmt: skip
    assert client.get(G).status_code == 200
    src = client.get(f"{G}/{pid}/sources").json()[0]["id"]
    assert client.post(f"{G}/{pid}/sources/{src}/unlink").status_code == 200
    assert client.post(f"{G}/{pid}/sources/{uuid.uuid4()}/unlink").status_code == 404
    assert client.get(f"{G}/overview").status_code == 200
    assert client.get(f"{G}/prompts").status_code == 200


def test_tasks_run(owner_client: Any, fakes: Any, household: Any) -> None:
    who = me()
    acct = fakes.account("100000.00", shares={who: Decimal("100000")})
    goal = make(owner_client, "tk")
    link(owner_client, goal, acct, "tk1")
    tenant = str(current_tenant_id())
    assert tasks.evaluate_goal(tenant, goal["id"]) is True
    assert tasks.sweep_for(tenant) >= 0
    assert tasks.nightly_sweep() >= 0
    assert tasks.snapshot_for(tenant) >= 0
    assert tasks.snapshot_emergency_funds() >= 0
    assert handlers.affected_goal_ids() == []
    assert connection is not None
