"""Remaining edges: reaction to posted entries, own-only views, unknown accounts, settings."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.common import events
from pfm.common.tenancy import current_tenant_id
from pfm.goals.application import ports as p
from pfm.goals.application.audit import SYSTEM
from pfm.goals.application.context import Caller
from pfm.goals.application.errors import NotAllowed, Problem
from pfm.goals.application.services import assumptions, earmarks
from pfm.goals.infrastructure import models as m
from pfm.ledger.application.events import EntriesPosted
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


def test_posting_enqueues_evaluation(
    owner_client: Any, fakes: Any, django_capture_on_commit_callbacks: Any
) -> None:
    who = owner_person()
    acct = fakes.account("100000.00", shares={who: Decimal("100000")})
    goal = make(owner_client, "ep")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="ep1",
    )  # fmt: skip
    with django_capture_on_commit_callbacks(execute=True):
        events.publish(EntriesPosted(current_tenant_id(), uuid.uuid4(), "expense", DAY, ()))
    assert m.Goal.objects.get(id=goal["id"]).status == "achieved"


def test_non_object_body_is_refused(owner_client: Any, fakes: Any) -> None:
    r = owner_client.post(f"{G}/reorder", [1, 2], format="json")
    assert r.status_code == 422


def test_own_only_view_after_unsharing(owner_client: Any, member: Any, fakes: Any) -> None:
    client, row = member
    acct = fakes.account("500.00", shares={row.person_id: Decimal("500")})
    goal = make(owner_client, "oo", shared=True)
    assert client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": "100.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="oo1",
    ).status_code == 201  # fmt: skip
    etag = owner_client.get(f"{G}/{goal['id']}")["ETag"]
    owner_client.patch(f"{G}/{goal['id']}", {"shared": False}, format="json", HTTP_IF_MATCH=etag)
    seen = client.get(f"{G}/{goal['id']}").json()
    assert seen["visible_progress"] is False and "progress_summary" not in seen
    assert client.get(f"{G}/{goal['id']}/progress").status_code == 404
    assert client.get(f"{G}/{goal['id']}/contributions").status_code == 200
    assert len(client.get(f"{G}/{goal['id']}/earmarks").json()) == 1
    caller = Caller(row.person_id, False, SYSTEM)
    assert len(earmarks.history(caller, uuid.UUID(goal["id"]))) == 1


def test_member_cannot_change_owners_earmark(owner_client: Any, member: Any, fakes: Any) -> None:
    client, _ = member
    who = owner_person()
    acct = fakes.account("500.00", shares={who: Decimal("500")})
    goal = make(owner_client, "mo", shared=True)
    em = owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": "100.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="mo1",
    ).json()  # fmt: skip
    r = client.post(
        f"{G}/{goal['id']}/earmarks/{em['id']}/changes", {"amount_after": "1.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="mo2",
    )  # fmt: skip
    assert r.status_code == 403


def test_inflation_progress_note_and_unknown_accounts(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("100.00", shares={who: Decimal("100")})
    goal = make(owner_client, "inf", inflation_rate="0.05")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="inf1",
    )  # fmt: skip
    note = owner_client.get(f"{G}/{goal['id']}/progress").json()["target"]["inflation_note"]
    assert "today's money" in note
    fakes.accounts.unavailable = True
    unknown = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert unknown["excludes_unknown_sources"] is True
    fakes.accounts.unavailable = False
    del fakes.accounts.items[acct]
    assert owner_client.get(f"{G}/{goal['id']}/progress").json()["sources"][0]["counted"] is None
    summary = owner_client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary")
    assert summary.status_code in (200, 404)


def test_contribution_rows_include_earmark_changes(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("500.00", shares={who: Decimal("500")})
    goal = make(owner_client, "ce")
    row = m.Earmark.objects.create(
        goal_id=goal["id"], account_id=acct, member_person_id=who, created_on=dt.date(2026, 9, 1)
    )
    m.EarmarkChange.objects.create(
        earmark=row, effective_on=dt.date(2026, 10, 5), amount_after=Decimal("100"),
        delta=Decimal("100"), reason="set",
    )  # fmt: skip
    body = owner_client.get(f"{G}/{goal['id']}/contributions").json()
    assert any(mo["net_contribution"]["amount"] == "100.00" for mo in body["months"])


def test_service_level_settings_guards(owner_client: Any, household: Any) -> None:
    owner = Caller(owner_person(), True, SYSTEM)
    other = Caller(uuid.uuid4(), False, SYSTEM)
    with pytest.raises(Problem):
        assumptions.update_rates(owner, {}, None)
    with pytest.raises(Problem):
        assumptions.update_rates(owner, {"boat": "0.1"}, None)
    with pytest.raises(NotAllowed):
        assumptions.update_rates(other, {"debt": "0.1"}, None)
    with pytest.raises(NotAllowed):
        assumptions.update_settings(other, {"default_emergency_months": 6})


def test_spent_needs_entries(owner_client: Any, fakes: Any) -> None:
    goal = make(owner_client, "ne")
    r = owner_client.post(
        f"{G}/{goal['id']}/spent", {"spent_on": "2026-11-20", "entries": []},
        format="json", HTTP_IDEMPOTENCY_KEY="ne1",
    )  # fmt: skip
    assert r.status_code == 422 and p is not None
