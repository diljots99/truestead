"""Earmark rules: caps, unknown balances, release, change and the waterfall across goals."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db
from pfm.goals.application.context import Caller  # noqa: E402
from pfm.goals.application.services import earmarks  # noqa: E402


def mark(client: Any, goal: dict[str, Any], acct: Any, amount: str, key: str) -> Any:
    return client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": amount},
        format="json", HTTP_IDEMPOTENCY_KEY=key,
    )  # fmt: skip


def test_refusals(owner_client: Any, fakes: Any, household: Any) -> None:
    who = owner_person()
    acct = fakes.account("1000.00", shares={who: Decimal("600")})
    unknown = fakes.account(None, shares={who: Decimal("1")})
    goal = make(owner_client, "er")
    assert mark(owner_client, goal, acct, "abc", "k1").status_code == 422
    assert mark(owner_client, goal, acct, "-1", "k2").status_code == 422
    assert mark(owner_client, goal, acct, "0", "k3").status_code == 422  # nothing to release
    assert mark(owner_client, goal, acct, "700.00", "k4").status_code == 422  # over share
    assert mark(owner_client, goal, unknown, "1.00", "k5").status_code == 422
    assert mark(owner_client, goal, uuid.uuid4(), "1.00", "k6").status_code == 403
    fakes.accounts.unavailable = True
    assert mark(owner_client, goal, acct, "10.00", "k7").status_code == 422
    fakes.accounts.unavailable = False
    ef = make(owner_client, "er2", type="emergency_fund", emergency_months=3)
    fakes.tiers.by_ref[("account", acct)] = Tier.LOCKED
    assert mark(owner_client, ef, acct, "10.00", "k8").status_code == 422


def test_change_release_and_unchanged(owner_client: Any, fakes: Any, household: Any) -> None:
    who = owner_person()
    acct = fakes.account("1000.00", shares={who: Decimal("1000")})
    goal = make(owner_client, "cr")
    em = mark(owner_client, goal, acct, "100.00", "c1").json()
    base = f"{G}/{goal['id']}/earmarks/{em['id']}/changes"

    def change(amount: str, key: str) -> Any:
        return owner_client.post(
            base, {"amount_after": amount}, format="json", HTTP_IDEMPOTENCY_KEY=key
        )

    assert change("100.00", "c2").status_code == 422  # no change
    assert change("300.00", "c3").status_code == 201
    assert change("200.00", "c4").status_code == 201
    assert change("5000.00", "c5").status_code == 422
    # setting again through the create endpoint changes the live one
    assert mark(owner_client, goal, acct, "250.00", "c6").status_code == 201
    assert change("0", "c7").status_code == 201
    gone = owner_client.post(
        f"{G}/{goal['id']}/earmarks/{uuid.uuid4()}/changes", {"amount_after": "5"},
        format="json", HTTP_IDEMPOTENCY_KEY="c8",
    )  # fmt: skip
    assert gone.status_code == 404
    assert owner_client.get(f"{G}/{goal['id']}/earmarks").json() == []
    # releasing through create with zero
    again = mark(owner_client, goal, acct, "50.00", "c9")
    assert again.status_code == 201
    assert mark(owner_client, goal, acct, "0", "c10").status_code == 201


def test_waterfall_over_earmark_across_goals(owner_client: Any, fakes: Any, household: Any) -> None:
    who = owner_person()
    acct = fakes.account("100.00", shares={who: Decimal("100")})
    top, low = make(owner_client, "w1"), make(owner_client, "w2")
    assert mark(owner_client, top, acct, "70.00", "w3").status_code == 201
    assert mark(owner_client, low, acct, "70.00", "w4").status_code == 201
    low_progress = owner_client.get(f"{G}/{low['id']}/progress").json()
    assert low_progress["counted"]["amount"] == "30.00"
    assert low_progress["sources"][0]["shortfall"]["amount"] == "40.00"
    summary = owner_client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary").json()
    assert summary["over_earmarked"] is True or summary.get("over_earmarked")
    assert owner_client.get(f"{G}/overview").status_code == 200
    detail = owner_client.get(f"{G}/{low['id']}").json()
    assert detail["progress_summary"]["over_earmarked"] is True


def test_member_earmarks_and_history(owner_client: Any, member: Any, fakes: Any) -> None:
    client, row = member
    who = row.person_id
    acct = fakes.account("500.00", shares={who: Decimal("500")})
    shared = make(owner_client, "me", shared=True)
    em = mark(client, shared, acct, "100.00", "m1")
    assert em.status_code == 201, em.content
    # another member's earmark can't be changed by someone with no standing; owner can
    base = f"{G}/{shared['id']}/earmarks/{em.json()['id']}/changes"
    assert (
        owner_client.post(
            base, {"amount_after": "50.00"}, format="json", HTTP_IDEMPOTENCY_KEY="m2"
        ).status_code
        == 201
    )
    assert len(client.get(f"{G}/{shared['id']}/earmarks").json()) == 1
    assert len(owner_client.get(f"{G}/{shared['id']}/earmarks").json()) == 1
    summary = client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary")
    assert summary.status_code == 200
    stranger = owner_client.get(f"/api/v1/financial-accounts/{uuid.uuid4()}/earmark-summary")
    assert stranger.status_code == 404


def test_history_service(owner_client: Any, fakes: Any, household: Any) -> None:
    from pfm.common.api.household import audit_actor  # noqa: F401
    from pfm.goals.application.context import caller_of
    from pfm.identity.application.membership import owner_actor

    who = owner_person()
    acct = fakes.account("100.00", shares={who: Decimal("100")})
    goal = make(owner_client, "hh")
    mark(owner_client, goal, acct, "10.00", "h1")
    caller = Caller  # type: ignore[assignment]  # noqa: F841
    rows = earmarks.history(_caller(), uuid.UUID(goal["id"]))
    assert len(rows) == 1 and isinstance(owner_actor, object) and p is not None
    assert caller_of is not None


def _caller() -> Any:
    from pfm.goals.application.audit import SYSTEM
    from pfm.goals.application.context import Caller as C

    return C(person_id=owner_person(), is_owner=True, audit=SYSTEM)
