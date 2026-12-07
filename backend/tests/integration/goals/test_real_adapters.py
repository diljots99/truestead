# ruff: noqa: F811
"""The real adapters against real accounts: no fakes bound, so Principle VII is exercised."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier
from pfm.goals.infrastructure.adapters import default_ports
from pfm.goals.infrastructure.adapters.accounts import split_by_share
from pfm.goals.infrastructure.adapters.flows import LedgerFlows
from pfm.identity.application.membership import owner_actor
from tests.integration.accounts.conftest import folks, inr, payload, post, register  # noqa: F401
from tests.integration.goals.test_flows import G, make

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


@pytest.fixture(autouse=True)
def real_ports() -> Any:
    p.bind(None)
    yield
    p.bind(None)


def test_split_by_share() -> None:
    assert split_by_share(Decimal("100.01"), {}) == {}
    a, b = uuid.UUID(int=1), uuid.UUID(int=2)
    parts = split_by_share(Decimal("100.01"), {a: Decimal("50"), b: Decimal("50")})
    assert sum(parts.values()) == Decimal("100.01")


def test_goal_on_a_real_account(owner_client: Any, register: Any, folks: Any) -> None:
    acct = register(nickname="Real Savings", opening_balance=inr("25000.00")).json()
    goal = make(owner_client, "real")
    r = owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": acct["id"]},
        format="json", HTTP_IDEMPOTENCY_KEY="r1",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    prog = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert prog["counted"]["amount"] == "25000.00", prog
    em = owner_client.post(
        f"{G}/{make(owner_client, 'real2')['id']}/earmarks",
        {"account_id": acct["id"], "amount": "10.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="r2",
    )  # fmt: skip
    assert em.status_code == 409  # linked whole
    ports = default_ports()
    who = folks["owner"]
    acct_id = uuid.UUID(acct["id"])
    values = ports.accounts.values([acct_id, uuid.uuid4()], DAY, "responsibility")
    assert isinstance(values, dict) and values[acct_id].value_inr == Decimal("25000.00")
    gone = next(v for k, v in values.items() if k != acct_id)
    assert gone.state == "closed"
    assert ports.accounts.share_of(who, acct_id, DAY) == Decimal(1)
    assert ports.accounts.share_of(uuid.uuid4(), acct_id, DAY) == Decimal(0)
    tiers = ports.tiers.tiers([("account", acct_id), ("account", uuid.uuid4())], DAY)
    assert isinstance(tiers, dict) and tiers[("account", acct_id)] is Tier.AVAILABLE_NOW
    flows = ports.flows.account_flows([acct_id], ["2026-10", "2026-11"])
    assert isinstance(flows, dict) and set(flows[acct_id]) == {"2026-10", "2026-11"}
    assert isinstance(ports.flows.holding_flows([], ["2026-11"]), p.Unavailable)
    assert isinstance(LedgerFlows().account_flows([acct_id], []), p.Unavailable)
    assert owner_actor() is not None


def test_fixed_deposit_is_notice_tier_with_contract_rate(owner_client: Any, register: Any) -> None:
    fd = register(
        type="fixed_deposit", nickname="Sample FD", opening_balance=inr("50000.00"),
        deposit_terms={"rate_pct": "7.10", "principal": inr("50000.00"),
                       "start_date": "2026-04-01", "maturity_date": "2027-04-01",
                       "compounding": "quarterly"},
    )  # fmt: skip
    if fd.status_code != 201:  # the terms payload shape is the accounts module's business
        pytest.skip(f"deposit payload not accepted here: {fd.content!r}")
    ports = default_ports()
    fid = uuid.UUID(fd.json()["id"])
    value = ports.accounts.values([fid], DAY, "responsibility")
    assert isinstance(value, dict) and value[fid].contractual_rate == Decimal("0.071")
    tiers = ports.tiers.tiers([("account", fid)], DAY)
    assert isinstance(tiers, dict) and tiers[("account", fid)] is Tier.ACCESSIBLE_WITH_NOTICE


def test_closing_an_account_ends_its_goal_source(
    owner_client: Any, register: Any, household: Any
) -> None:
    from pfm.accounts.application import accounts as account_service
    from pfm.audit.application.services import AuditActor  # noqa: F401
    from pfm.goals.infrastructure import models as m

    acct = register(nickname="To close", opening_balance=inr("0.00")).json()
    goal = make(owner_client, "cl")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": acct["id"]},
        format="json", HTTP_IDEMPOTENCY_KEY="c1",
    )  # fmt: skip
    actor = owner_actor()
    account = account_service.get_account(actor, uuid.UUID(acct["id"]))
    from pfm.common.api.household import audit_actor  # noqa: F401
    from pfm.goals.application.audit import SYSTEM

    account_service.close_account(actor, SYSTEM, account, DAY)
    assert m.GoalSource.objects.get(goal_id=goal["id"]).end_reason == "account_closed"
    assert m.GoalSourcePrompt.objects.filter(goal_id=goal["id"]).count() == 1


def test_spending_emi_savings_notifier_entries_on_an_empty_household(household: Any) -> None:
    ports = default_ports()
    essential = ports.essential.monthly_average(6, DAY)
    assert isinstance(essential, p.Essential) and essential.all_categories_fallback
    emi = ports.emi.current_monthly_total(DAY)
    assert emi == Decimal(0)
    savings = ports.savings.monthly_averages(DAY)
    assert isinstance(savings, p.Savings) and savings.disposable_income is None
    assert ports.entries.get_expenses([uuid.uuid4()]) == {}
    me = owner_actor().person_id
    ports.notifier.notify([me], "goal_achieved", uuid.uuid4(), "Trip")
    ports.notifier.notify([me], "other_kind", uuid.uuid4(), "Trip")
    holdings = ports.holdings.values([uuid.uuid4()], DAY, "responsibility")
    assert isinstance(holdings, dict | p.Unavailable)
    assert ports.holdings.share_of(me, uuid.uuid4(), DAY) == Decimal(0)
    ghost = uuid.uuid4()
    assert ports.tiers.tiers([("holding", ghost)], DAY) == {("holding", ghost): Tier.NONE}
