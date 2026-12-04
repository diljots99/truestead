"""Goals API flows against fake ports: create, link, earmark, progress, projection, close."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.application import membership

pytestmark = pytest.mark.django_db

G = "/api/v1/goals"


def make(client: Any, key: str, **over: Any) -> dict[str, Any]:
    body = {
        "name": f"Trip {key}", "type": "vacation", "scope": "household",
        "target_amount": {"amount": "100000.00", "currency": "INR"},
        "target_date": "2028-01-01",
    }  # fmt: skip
    body.update(over)
    r = client.post(G, body, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert r.status_code == 201, r.content
    return r.json()


def owner_person() -> Any:
    return membership.owner_actor().person_id


def test_link_progress_and_unlink(owner_client: Any, fakes: Any, household: Any) -> None:
    me = owner_person()
    acct = fakes.account("40000.00", shares={me: Decimal("40000.00")})
    goal = make(owner_client, "a")
    r = owner_client.post(
        f"{G}/{goal['id']}/sources",
        {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="s1",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    prog = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert prog["counted"]["amount"] == "40000.00" and prog["percent"] == "40.0"
    assert prog["label"] == "fact"
    srcs = owner_client.get(f"{G}/{goal['id']}/sources").json()
    assert len(srcs) == 1
    again = owner_client.post(
        f"{G}/{make(owner_client, 'b')['id']}/sources",
        {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="s2",
    )  # fmt: skip
    assert again.status_code == 409
    sid = srcs[0]["id"]
    assert owner_client.post(f"{G}/{goal['id']}/sources/{sid}/unlink").status_code == 200
    assert owner_client.get(f"{G}/{goal['id']}/progress").json()["no_money_linked"] is True


def test_unknown_source_is_not_zero(owner_client: Any, fakes: Any, household: Any) -> None:
    me = owner_person()
    acct = fakes.account(None, shares={me: Decimal(0)})
    goal = make(owner_client, "u")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="u1",
    )  # fmt: skip
    prog = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert prog["excludes_unknown_sources"] is True
    assert prog["sources"][0]["counted"] is None


def test_earmark_flow_and_summary(owner_client: Any, fakes: Any, household: Any) -> None:
    me = owner_person()
    acct = fakes.account("100000.00", shares={me: Decimal("100000.00")})
    goal = make(owner_client, "e")
    r = owner_client.post(
        f"{G}/{goal['id']}/earmarks", {"account_id": str(acct), "amount": "30000.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="e1",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    em = r.json()
    ch = owner_client.post(
        f"{G}/{goal['id']}/earmarks/{em['id']}/changes", {"amount_after": "50000.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="e2",
    )  # fmt: skip
    assert ch.status_code == 201, ch.content
    assert ch.json()["amount"]["amount"] == "50000.00"
    assert len(owner_client.get(f"{G}/{goal['id']}/earmarks").json()) == 1
    summary = owner_client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary")
    assert summary.status_code == 200, summary.content
    prog = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert prog["counted"]["amount"] == "50000.00"


def test_patch_needs_if_match(owner_client: Any, fakes: Any) -> None:
    goal = make(owner_client, "p")
    assert owner_client.patch(f"{G}/{goal['id']}", {"name": "X"}, format="json").status_code == 428
    got = owner_client.get(f"{G}/{goal['id']}")
    etag = got["ETag"]
    ok = owner_client.patch(f"{G}/{goal['id']}", {"name": "New"}, format="json", HTTP_IF_MATCH=etag)
    assert ok.status_code == 200 and ok.json()["name"] == "New"
    stale = owner_client.patch(
        f"{G}/{goal['id']}", {"name": "Z"}, format="json", HTTP_IF_MATCH=etag
    )
    assert stale.status_code == 412


def test_projection_contributions_overrides(owner_client: Any, fakes: Any, household: Any) -> None:
    me = owner_person()
    acct = fakes.account("20000.00", shares={me: Decimal("20000.00")})
    goal = make(owner_client, "pj", planned_monthly={"amount": "5000.00", "currency": "INR"})
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="pj1",
    )  # fmt: skip
    proj = owner_client.get(f"{G}/{goal['id']}/projection")
    assert proj.status_code == 200, proj.content
    assert owner_client.get(f"{G}/{goal['id']}/contributions").status_code == 200
    put = owner_client.put(
        f"{G}/{goal['id']}/return-overrides",
        [{"asset_type": "cash_savings", "annual_rate": "0.05"}], format="json",
    )  # fmt: skip
    assert put.status_code == 200, put.content


def test_emergency_fund(owner_client: Any, fakes: Any, household: Any) -> None:
    goal = make(owner_client, "ef", type="emergency_fund", emergency_months=6)
    ef = owner_client.get(f"{G}/{goal['id']}/emergency-fund")
    assert ef.status_code == 200, ef.content
    pat = owner_client.patch(
        f"{G}/{goal['id']}/emergency-fund", {"months_multiple": 9}, format="json"
    )
    assert pat.status_code == 200, pat.content
    assert owner_client.get(f"{G}/{goal['id']}/emergency-fund/snapshots").status_code == 200


def test_spent_abandon_outcome(owner_client: Any, fakes: Any) -> None:
    import datetime as dt

    from pfm.common.ids import uuid7
    from pfm.goals.application.ports import ExpenseEntry

    eid = uuid7()
    fakes.entries.items[eid] = ExpenseEntry(eid, Decimal("90000.00"), dt.date(2026, 11, 20))
    g1 = make(owner_client, "sp")
    r = owner_client.post(
        f"{G}/{g1['id']}/spent", {"spent_on": "2026-11-30", "entries": [{"entry_id": str(eid)}]},
        format="json", HTTP_IDEMPOTENCY_KEY="sp1",
    )  # fmt: skip
    assert r.status_code == 200, r.content
    assert owner_client.get(f"{G}/{g1['id']}/outcome").status_code == 200
    g2 = make(owner_client, "ab")
    ab = owner_client.post(f"{G}/{g2['id']}/abandon", format="json", HTTP_IDEMPOTENCY_KEY="ab1")
    assert ab.status_code == 200, ab.content


def test_overview_prompts_reorder_rates(owner_client: Any, fakes: Any) -> None:
    a, b = make(owner_client, "o1"), make(owner_client, "o2")
    assert owner_client.get(f"{G}/overview").status_code == 200
    assert owner_client.get(f"{G}/prompts").status_code == 200
    ro = owner_client.post(f"{G}/reorder", {"goal_ids": [b["id"], a["id"]]}, format="json")
    assert ro.status_code == 204, ro.content
    rates = owner_client.get(f"{G}/rate-assumptions")
    assert rates.status_code == 200, rates.content
    up = owner_client.put(
        f"{G}/rate-assumptions", {"rates": [{"asset_type": "cash_savings", "annual_rate": "0.04"}]},
        format="json",
    )  # fmt: skip
    assert up.status_code == 200, up.content
